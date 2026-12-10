"""Custom field business rules.

Any active member can read; only owners and admins (`Membership.can_manage`)
can write. All reads go through `for_tenant` / `get_for_tenant`.

Keys are generated from the name once and never change or get reused (not even
after the field is deleted), because values stored on records are keyed by them.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Prefetch, Q, QuerySet
from django.utils import timezone
from django.utils.text import slugify

from app.common.exceptions import Conflict, InvalidData, NotAllowed, NotFound
from app.companies.models import Company, Membership
from app.companies.tenancy import get_for_tenant
from app.customfields.models import (
    OPTION_TYPES,
    FieldDefinition,
    FieldEntity,
    FieldOption,
    FieldType,
)

DUPLICATE_NAME = "A field with this name already exists."
LAST_OPTION = "A field of this type must have at least one option."
UPDATABLE_FIELDS = frozenset({"name", "is_required", "options"})
IMMUTABLE_FIELDS = frozenset({"key", "entity", "field_type"})
KEY_MAX_LENGTH = 45  # leaves room for a `_NN` suffix within the 50-char column
TEMP_LABEL = "~tmp~{}"


# ---------- helpers ----------


def _require_manager(actor: Membership) -> None:
    if not actor.can_manage:
        raise NotAllowed("Only owners and admins can manage custom fields.")


def _clean_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise InvalidData("The field name cannot be blank.")
    return name


def _lock_company(company_id: Any) -> None:
    """Serialize field creation / position changes within a company."""
    Company.objects.select_for_update().get(pk=company_id)


def name_taken(company_id: Any, entity: str, name: str, *, exclude_id: int | None = None) -> bool:
    taken = FieldDefinition.objects.for_company(company_id).filter(entity=entity, name__iexact=name)
    if exclude_id is not None:
        taken = taken.exclude(pk=exclude_id)
    return taken.exists()


def _generate_key(company_id: Any, entity: str, name: str) -> str:
    base = slugify(name).replace("-", "_")[:KEY_MAX_LENGTH].strip("_") or "field"
    used = set(
        FieldDefinition.all_objects.for_company(company_id)
        .filter(entity=entity, key__startswith=base)
        .values_list("key", flat=True)
    )
    key, n = base, 1
    while key in used:
        n += 1
        key = f"{base}_{n}"
    return key


def _alive_of(company_id: Any, entity: str) -> QuerySet[FieldDefinition]:
    return FieldDefinition.objects.for_company(company_id).filter(entity=entity)


def _renumber(fields: Sequence[FieldDefinition]) -> None:
    now = timezone.now()
    changed = []
    for index, field in enumerate(fields):
        if field.position != index:
            field.position = index
            field.updated_at = now
            changed.append(field)
    if changed:
        FieldDefinition.objects.bulk_update(changed, ["position", "updated_at"])


def _renumber_options(options: Sequence[FieldOption]) -> None:
    now = timezone.now()
    changed = []
    for index, option in enumerate(options):
        if option.position != index:
            option.position = index
            option.updated_at = now
            changed.append(option)
    if changed:
        FieldOption.objects.bulk_update(changed, ["position", "updated_at"])


def _alive_options_of(field: FieldDefinition) -> QuerySet[FieldOption]:
    return FieldOption.objects.filter(field=field).order_by("position", "pk")


def _clean_labels(labels: Sequence[str]) -> list[str]:
    cleaned = [label.strip() for label in labels]
    if any(not label for label in cleaned):
        raise InvalidData("Option labels cannot be blank.")
    if len({label.lower() for label in cleaned}) != len(cleaned):
        raise InvalidData("Option labels must be unique.")
    return cleaned


def _validate_options_for_type(field_type: str, count: int) -> None:
    if field_type in OPTION_TYPES:
        if count == 0:
            raise InvalidData(LAST_OPTION)
    elif count:
        raise InvalidData("Only single_option and multiple_options fields accept options.")


def _insert_field(
    company: Company,
    *,
    entity: str,
    name: str,
    field_type: str,
    is_required: bool,
    labels: Sequence[str],
) -> FieldDefinition:
    if name_taken(company.pk, entity, name):
        raise Conflict(DUPLICATE_NAME)
    try:
        with transaction.atomic():
            field = FieldDefinition.objects.create(
                company=company,
                entity=entity,
                name=name,
                key=_generate_key(company.pk, entity, name),
                field_type=field_type,
                is_required=is_required,
                position=_alive_of(company.pk, entity).count(),
            )
    except IntegrityError:
        raise Conflict(DUPLICATE_NAME) from None
    for position, label in enumerate(labels):
        FieldOption.objects.create(company=company, field=field, label=label, position=position)
    return field


# ---------- reads ----------


def list_fields(actor: Membership, *, filters: Q | None = None) -> QuerySet[FieldDefinition]:
    """Fields with their alive options prefetched (no N+1 when serialized)."""
    options = Prefetch("options", queryset=FieldOption.objects.order_by("position", "pk"))
    return (
        FieldDefinition.objects.for_tenant(actor).filter(filters or Q()).prefetch_related(options)
    )


def get_field(actor: Membership, field_id: int) -> FieldDefinition:
    field = list_fields(actor).filter(pk=field_id).first()
    if field is None:
        # Same error as get_for_tenant: other tenants / deleted look identical.
        raise NotFound("Field definition not found.")
    return field


# ---------- writes ----------


@transaction.atomic
def create_field(
    *,
    actor: Membership,
    entity: str,
    name: str,
    field_type: str,
    is_required: bool = False,
    options: Sequence[str] = (),
) -> FieldDefinition:
    _require_manager(actor)
    if entity not in FieldEntity.values:
        raise InvalidData(f"Unknown entity: {entity}.")
    if field_type not in FieldType.values:
        raise InvalidData(f"Unknown field type: {field_type}.")
    name = _clean_name(name)
    labels = _clean_labels(options)
    _validate_options_for_type(field_type, len(labels))
    _lock_company(actor.company_id)
    return _insert_field(
        actor.company,
        entity=entity,
        name=name,
        field_type=field_type,
        is_required=is_required,
        labels=labels,
    )


@transaction.atomic
def update_field(*, actor: Membership, field_id: int, **fields: Any) -> FieldDefinition:
    """Update name, is_required and/or the option list.

    Turning `is_required` on does NOT backfill or validate existing records: it
    only applies to values written from then on.

    `options` is the full desired list, in order, of `{"id": int | None, "label": str}`:
    known ids are relabeled/repositioned, `None` creates, omitted ones are removed.
    """
    _require_manager(actor)
    immutable = sorted(set(fields) & IMMUTABLE_FIELDS)
    if immutable:
        raise InvalidData(f"{', '.join(immutable)} cannot be changed.")
    unknown = sorted(set(fields) - UPDATABLE_FIELDS)
    if unknown:
        raise InvalidData(f"Unknown field attributes: {', '.join(unknown)}.")
    get_for_tenant(FieldDefinition, actor, field_id)  # NotFound before locking
    _lock_company(actor.company_id)
    field = FieldDefinition.objects.for_tenant(actor).select_for_update().get(pk=field_id)
    update_fields = []
    if "name" in fields:
        name = _clean_name(fields["name"])
        if name_taken(actor.company_id, field.entity, name, exclude_id=field.pk):
            raise Conflict(DUPLICATE_NAME)
        field.name = name
        update_fields.append("name")
    if "is_required" in fields:
        field.is_required = bool(fields["is_required"])
        update_fields.append("is_required")
    if update_fields:
        try:
            with transaction.atomic():
                field.save(update_fields=[*update_fields, "updated_at"])
        except IntegrityError:
            raise Conflict(DUPLICATE_NAME) from None
    if "options" in fields:
        set_options(field, fields["options"])
    return field


def validate_option_list(field_type: str, desired: Sequence[Mapping]) -> list[str]:
    """Check a desired option list against the field type; returns clean labels."""
    labels = _clean_labels([item["label"] for item in desired])
    _validate_options_for_type(field_type, len(labels))
    return labels


@transaction.atomic
def set_options(field: FieldDefinition, desired: Sequence[Mapping]) -> None:
    """Staff-level (no actor): make the field's alive options match `desired`, a
    full ordered list of `{"id": int | None, "label": str}`. Known ids are
    relabeled/repositioned, `None` creates, alive options left out are soft-deleted."""
    if field.field_type not in OPTION_TYPES:
        raise InvalidData("Only single_option and multiple_options fields accept options.")
    labels = validate_option_list(field.field_type, desired)
    ids = [item.get("id") for item in desired if item.get("id") is not None]
    if len(ids) != len(set(ids)):
        raise InvalidData("An option id can only appear once.")
    current = {o.pk: o for o in _alive_options_of(field)}
    if set(ids) - set(current):
        raise InvalidData("Unknown option id for this field.")
    now = timezone.now()
    removed = [pk for pk in current if pk not in set(ids)]
    FieldOption.objects.filter(pk__in=removed).update(deleted_at=now, updated_at=now)
    # Park relabeled options on throwaway labels first, so swapping labels
    # between options never trips the alive-unique constraint mid-way.
    renamed = [
        current[item["id"]]
        for item, label in zip(desired, labels, strict=True)
        if item.get("id") is not None and current[item["id"]].label != label
    ]
    for option in renamed:
        option.label = TEMP_LABEL.format(option.pk)
    if renamed:
        FieldOption.objects.bulk_update(renamed, ["label"])
    for position, (item, label) in enumerate(zip(desired, labels, strict=True)):
        if item.get("id") is None:
            option = FieldOption(company=field.company, field=field, label=label)
        else:
            option = current[item["id"]]
        option.label = label
        option.position = position
        option.save()


@transaction.atomic
def reorder_fields(
    *, actor: Membership, entity: str, field_ids: Sequence[int]
) -> list[FieldDefinition]:
    _require_manager(actor)
    if entity not in FieldEntity.values:
        raise InvalidData(f"Unknown entity: {entity}.")
    _lock_company(actor.company_id)
    fields = {f.pk: f for f in _alive_of(actor.company_id, entity)}
    if len(field_ids) != len(set(field_ids)) or set(field_ids) != set(fields):
        raise InvalidData("field_ids must list every field of the entity exactly once.")
    _renumber([fields[pk] for pk in field_ids])
    return list(list_fields(actor).filter(entity=entity))


def delete_field(*, actor: Membership, field_id: int) -> None:
    _require_manager(actor)
    soft_delete_field(get_for_tenant(FieldDefinition, actor, field_id))


@transaction.atomic
def soft_delete_field(field: FieldDefinition) -> None:
    """Staff-level (no actor): used by the API and the admin. The field and its
    alive options share one timestamp so a restore knows which options went with
    it. The remaining fields of the entity are renumbered."""
    _lock_company(field.company_id)
    now = timezone.now()
    FieldOption.all_objects.filter(field=field, deleted_at__isnull=True).update(
        deleted_at=now, updated_at=now
    )
    FieldDefinition.all_objects.filter(pk=field.pk).update(deleted_at=now, updated_at=now)
    field.deleted_at = now
    field.updated_at = now
    _renumber(list(_alive_of(field.company_id, field.entity)))


@transaction.atomic
def restore_field(field: FieldDefinition) -> None:
    """Staff-level: bring back the field (at the end of its entity's list) and
    the options deleted together with it."""
    deleted_at = field.deleted_at
    if deleted_at is None:
        return
    _lock_company(field.company_id)
    if name_taken(field.company_id, field.entity, field.name):
        raise Conflict(DUPLICATE_NAME)
    position = _alive_of(field.company_id, field.entity).count()
    now = timezone.now()
    FieldDefinition.all_objects.filter(pk=field.pk).update(
        deleted_at=None, updated_at=now, position=position
    )
    field.deleted_at = None
    field.updated_at = now
    field.position = position
    FieldOption.all_objects.filter(field=field, deleted_at=deleted_at).update(
        deleted_at=None, updated_at=now
    )


@transaction.atomic
def soft_delete_option(option: FieldOption) -> None:
    """Staff-level: soft delete one option (an option field keeps at least one)."""
    field = FieldDefinition.all_objects.select_for_update().get(pk=option.field_id)
    remaining = [o for o in _alive_options_of(field) if o.pk != option.pk]
    if not remaining:
        raise Conflict(LAST_OPTION)
    option.soft_delete()
    _renumber_options(remaining)


@transaction.atomic
def restore_option(option: FieldOption) -> None:
    """Staff-level: restore an option at the end of its (alive) field."""
    field = FieldDefinition.all_objects.select_for_update().get(pk=option.field_id)
    if field.is_deleted:
        raise Conflict("Restore the field first.")
    if _alive_options_of(field).filter(label__iexact=option.label).exists():
        raise Conflict("An option with this label already exists.")
    position = _alive_options_of(field).count()
    option.restore()
    FieldOption.all_objects.filter(pk=option.pk).update(position=position)
    option.position = position


def prepare_new_field(field: FieldDefinition) -> None:
    """Staff-level: give a field created outside `create_field` (the admin) its
    generated key and its place at the end of the entity's list."""
    field.key = _generate_key(field.company_id, field.entity, field.name)
    field.position = _alive_of(field.company_id, field.entity).count()
