"""Custom field business rules.

Any active member can read; only owners and admins (`Membership.can_manage`)
can write. All reads go through `for_tenant` / `get_for_tenant`.

Keys are generated from the name once and never change or get reused (not even
after the field is deleted), because values stored on records are keyed by them.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date
from decimal import Decimal, InvalidOperation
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
    FieldGroup,
    FieldOption,
    FieldType,
    StandardDealField,
    StandardDealFieldKey,
)
from app.deals.models import Deal
from app.pipelines.models import Stage

DUPLICATE_NAME = "A field with this name already exists."
DUPLICATE_GROUP = "A group with this name already exists."
LAST_OPTION = "A field of this type must have at least one option."
UPDATABLE_FIELDS = frozenset(
    {"name", "is_important", "is_required", "all_stages", "stage_ids", "options", "group_id"}
)
RULE_KEYS = frozenset({"is_important", "is_required", "all_stages", "stage_ids"})
IMMUTABLE_FIELDS = frozenset({"key", "entity", "field_type"})
KEY_MAX_LENGTH = 45  # leaves room for a `_NN` suffix within the 50-char column
TEMP_LABEL = "~tmp~{}"
DEAL_ONLY_RULES = "Important, required and stages only apply to deal fields."
STANDARD_NAMES = {
    StandardDealFieldKey.VALUE: "Value",
    StandardDealFieldKey.PERSON: "Person",
    StandardDealFieldKey.CORPORATION: "Corporation",
    StandardDealFieldKey.OWNER: "Owner",
    StandardDealFieldKey.TAGS: "Tags",
}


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


def validate_rule(
    *,
    company_id: Any,
    entity: str,
    is_important: bool,
    is_required: bool,
    all_stages: bool,
    stages: Sequence[Stage],
) -> None:
    """Important / required / stage settings only exist for deal fields, a set of
    stages is needed unless the field covers all of them, and the stages must be
    alive ones of the field's company (also used by the admin)."""
    if entity != FieldEntity.DEAL and (is_important or is_required or not all_stages or stages):
        raise InvalidData(DEAL_ONLY_RULES)
    if not all_stages and not stages:
        raise InvalidData("Pick at least one stage.")
    if any(stage.company_id != company_id or stage.is_deleted for stage in stages):
        raise InvalidData("Unknown stage.")


def _stages(actor: Membership, stage_ids: Iterable[int]) -> list[Stage]:
    ids = set(stage_ids)
    stages = list(Stage.objects.for_tenant(actor).filter(pk__in=ids))
    if len(stages) != len(ids):
        raise InvalidData("Unknown stage.")
    return stages


def _resolve_rule(
    actor: Membership,
    entity: str,
    current: FieldDefinition | StandardDealField | None,
    fields: Mapping,
) -> dict[str, Any]:
    """The settings left after applying `fields` (PATCH style) on `current`,
    validated as a whole. `stages` is empty when `all_stages`."""

    def pick(name: str, default: Any) -> Any:
        return fields[name] if name in fields else getattr(current, name, default)

    stages = (
        _stages(actor, fields["stage_ids"])
        if "stage_ids" in fields
        else (list(current.stages.all()) if current else [])
    )
    rule = {
        "is_important": bool(pick("is_important", False)),
        "is_required": bool(pick("is_required", False)),
        "all_stages": bool(pick("all_stages", True)),
    }
    validate_rule(company_id=actor.company_id, entity=entity, stages=stages, **rule)
    return {**rule, "stages": [] if rule["all_stages"] else stages}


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


def _group(actor: Membership, group_id: int | None, entity: str) -> FieldGroup | None:
    if group_id is None:
        return None
    group = FieldGroup.objects.for_tenant(actor).filter(pk=group_id, entity=entity).first()
    if group is None:
        raise InvalidData("Unknown group.")
    return group


def _insert_field(
    company: Company,
    *,
    entity: str,
    name: str,
    field_type: str,
    rule: Mapping[str, Any],
    labels: Sequence[str],
    group: FieldGroup | None = None,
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
                is_important=rule["is_important"],
                is_required=rule["is_required"],
                all_stages=rule["all_stages"],
                group=group,
                position=_alive_of(company.pk, entity).count(),
            )
            field.stages.set(rule["stages"])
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
        FieldDefinition.objects.for_tenant(actor)
        .filter(filters or Q())
        .prefetch_related(options, "stages")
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
    is_important: bool = False,
    is_required: bool = False,
    all_stages: bool = True,
    stage_ids: Iterable[int] = (),
    options: Sequence[str] = (),
    group_id: int | None = None,
) -> FieldDefinition:
    _require_manager(actor)
    if entity not in FieldEntity.values:
        raise InvalidData(f"Unknown entity: {entity}.")
    if field_type not in FieldType.values:
        raise InvalidData(f"Unknown field type: {field_type}.")
    name = _clean_name(name)
    labels = _clean_labels(options)
    _validate_options_for_type(field_type, len(labels))
    rule = _resolve_rule(
        actor,
        entity,
        None,
        {
            "is_important": is_important,
            "is_required": is_required,
            "all_stages": all_stages,
            "stage_ids": stage_ids,
        },
    )
    group = _group(actor, group_id, entity)
    _lock_company(actor.company_id)
    return _insert_field(
        actor.company,
        entity=entity,
        name=name,
        field_type=field_type,
        rule=rule,
        labels=labels,
        group=group,
    )


@transaction.atomic
def update_field(*, actor: Membership, field_id: int, **fields: Any) -> FieldDefinition:
    """Update name, is_important, is_required, all_stages, stage_ids, group_id (null
    ungroups) and/or the option list.

    `stage_ids` replaces the whole set; the resulting settings are validated as a
    whole. Turning a requirement on does NOT validate existing deals: it only applies
    when a deal enters one of the stages.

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
    # Only when the settings change: a rename must not trip over stages deleted since.
    changes_rule = bool(RULE_KEYS & set(fields))
    rule = _resolve_rule(actor, field.entity, field, fields) if changes_rule else {}
    if "name" in fields:
        name = _clean_name(fields["name"])
        if name_taken(actor.company_id, field.entity, name, exclude_id=field.pk):
            raise Conflict(DUPLICATE_NAME)
        field.name = name
        update_fields.append("name")
    if changes_rule:
        field.is_important = rule["is_important"]
        field.is_required = rule["is_required"]
        field.all_stages = rule["all_stages"]
        update_fields += ["is_important", "is_required", "all_stages"]
    if "group_id" in fields:
        field.group = _group(actor, fields["group_id"], field.entity)
        update_fields.append("group")
    if update_fields:
        try:
            with transaction.atomic():
                field.save(update_fields=[*update_fields, "updated_at"])
        except IntegrityError:
            raise Conflict(DUPLICATE_NAME) from None
    if changes_rule:
        field.stages.set(rule["stages"])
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
    if field.group_id is not None and not FieldGroup.objects.filter(pk=field.group_id).exists():
        field.group = None
    FieldDefinition.all_objects.filter(pk=field.pk).update(
        deleted_at=None, updated_at=now, position=position, group=field.group_id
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


# ---------- groups ----------


def _alive_groups(company_id: Any, entity: str) -> QuerySet[FieldGroup]:
    return FieldGroup.objects.for_company(company_id).filter(entity=entity)


def _renumber_groups(groups: Sequence[FieldGroup]) -> None:
    now = timezone.now()
    changed = []
    for index, group in enumerate(groups):
        if group.position != index:
            group.position = index
            group.updated_at = now
            changed.append(group)
    if changed:
        FieldGroup.objects.bulk_update(changed, ["position", "updated_at"])


def group_name_taken(
    company_id: Any, entity: str, name: str, *, exclude_id: int | None = None
) -> bool:
    taken = _alive_groups(company_id, entity).filter(name__iexact=name)
    if exclude_id is not None:
        taken = taken.exclude(pk=exclude_id)
    return taken.exists()


def list_groups(actor: Membership, *, filters: Q | None = None) -> QuerySet[FieldGroup]:
    return FieldGroup.objects.for_tenant(actor).filter(filters or Q())


@transaction.atomic
def create_group(*, actor: Membership, entity: str, name: str) -> FieldGroup:
    _require_manager(actor)
    if entity not in FieldEntity.values:
        raise InvalidData(f"Unknown entity: {entity}.")
    name = _clean_name(name)
    _lock_company(actor.company_id)
    if group_name_taken(actor.company_id, entity, name):
        raise Conflict(DUPLICATE_GROUP)
    return FieldGroup.objects.create(
        company=actor.company,
        entity=entity,
        name=name,
        position=_alive_groups(actor.company_id, entity).count(),
    )


@transaction.atomic
def update_group(*, actor: Membership, group_id: int, name: str) -> FieldGroup:
    _require_manager(actor)
    get_for_tenant(FieldGroup, actor, group_id)  # NotFound before locking
    _lock_company(actor.company_id)
    group = FieldGroup.objects.for_tenant(actor).select_for_update().get(pk=group_id)
    name = _clean_name(name)
    if group_name_taken(actor.company_id, group.entity, name, exclude_id=group.pk):
        raise Conflict(DUPLICATE_GROUP)
    group.name = name
    group.save(update_fields=["name", "updated_at"])
    return group


@transaction.atomic
def reorder_groups(*, actor: Membership, entity: str, group_ids: Sequence[int]) -> list[FieldGroup]:
    _require_manager(actor)
    if entity not in FieldEntity.values:
        raise InvalidData(f"Unknown entity: {entity}.")
    _lock_company(actor.company_id)
    groups = {g.pk: g for g in _alive_groups(actor.company_id, entity)}
    if len(group_ids) != len(set(group_ids)) or set(group_ids) != set(groups):
        raise InvalidData("group_ids must list every group of the entity exactly once.")
    _renumber_groups([groups[pk] for pk in group_ids])
    return list(_alive_groups(actor.company_id, entity))


def delete_group(*, actor: Membership, group_id: int) -> None:
    _require_manager(actor)
    soft_delete_group(get_for_tenant(FieldGroup, actor, group_id))


@transaction.atomic
def soft_delete_group(group: FieldGroup) -> None:
    """Staff-level (no actor): used by the API and the admin. Its alive fields
    become ungrouped and the remaining groups are renumbered."""
    _lock_company(group.company_id)
    now = timezone.now()
    FieldDefinition.objects.filter(group=group).update(group=None)
    FieldGroup.all_objects.filter(pk=group.pk).update(deleted_at=now, updated_at=now)
    group.deleted_at = now
    group.updated_at = now
    _renumber_groups(list(_alive_groups(group.company_id, group.entity)))


@transaction.atomic
def restore_group(group: FieldGroup) -> None:
    """Staff-level: bring the group back at the end of its entity's list (empty)."""
    if group.deleted_at is None:
        return
    _lock_company(group.company_id)
    if group_name_taken(group.company_id, group.entity, group.name):
        raise Conflict(DUPLICATE_GROUP)
    position = _alive_groups(group.company_id, group.entity).count()
    group.restore()
    FieldGroup.all_objects.filter(pk=group.pk).update(position=position)
    group.position = position


def prepare_new_group(group: FieldGroup) -> None:
    """Staff-level: place a group created in the admin at the end of its entity's list."""
    group.position = _alive_groups(group.company_id, group.entity).count()


# ---------- values ----------

TEXT_MAX = 255
LONG_TEXT_MAX = 10000


def _text(value: Any, max_length: int) -> str:
    if not isinstance(value, str) or len(value.strip()) > max_length:
        raise ValueError
    return value.strip()


def _decimal(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, int | float | Decimal | str):
        raise ValueError
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation:
        raise ValueError from None
    if not number.is_finite():
        raise ValueError
    return number


def _number(value: Any) -> int | float:
    number = _decimal(value)
    return int(number) if number == number.to_integral_value() else float(number)


def _money(value: Any) -> str:
    try:
        return f"{_decimal(value).quantize(Decimal('0.01')):.2f}"
    except InvalidOperation:  # too many digits for the context precision
        raise ValueError from None


def _date(value: Any) -> str:
    text = _text(value, 10)
    if date.fromisoformat(text).isoformat() != text:
        raise ValueError
    return text


def _boolean(value: Any) -> bool:
    if not isinstance(value, bool):
        raise ValueError
    return value


def _id_in(value: Any, valid: set[int]) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value not in valid:
        raise ValueError
    return value


def _list(value: Any) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError
    return value


def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip()) or value == []


def _cleaner(actor: Membership, field: FieldDefinition) -> Callable[[Any], Any]:
    match field.field_type:
        case FieldType.TEXT:
            return lambda v: _text(v, TEXT_MAX)
        case FieldType.LONG_TEXT:
            return lambda v: _text(v, LONG_TEXT_MAX)
        case FieldType.NUMBER:
            return _number
        case FieldType.MONEY:
            return _money
        case FieldType.DATE:
            return _date
        case FieldType.BOOLEAN:
            return _boolean
        case FieldType.USER:
            members = Membership.objects.active().filter(company_id=actor.company_id)
            users = set(members.values_list("user_id", flat=True))
            return lambda v: _id_in(v, users)
        case _:  # single_option / multiple_options
            options = set(FieldOption.objects.filter(field=field).values_list("pk", flat=True))
            if field.field_type == FieldType.SINGLE_OPTION:
                return lambda v: _id_in(v, options)
            return lambda v: sorted({_id_in(item, options) for item in _list(v)})


def clean_values(
    actor: Membership,
    entity: str,
    values: Mapping[str, Any],
    *,
    current: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The custom field values to store: `current` with `values` merged in, key by key.

    Keys must belong to an alive field of `entity` in the actor's company. An empty
    value (null, blank string, empty list) removes the key; keys of deleted fields
    already stored are kept. Required-in-stage rules are enforced by the deals service.
    """
    result = dict(current or {})
    if not values:
        return result
    fields = {f.key: f for f in FieldDefinition.objects.for_tenant(actor).filter(entity=entity)}
    for key, value in values.items():
        field = fields.get(key)
        if field is None:
            raise InvalidData(f"Unknown custom field: {key}.")
        if _is_empty(value):
            result.pop(key, None)
            continue
        try:
            result[key] = _cleaner(actor, field)(value)
        except ValueError:
            raise InvalidData(f"Invalid value for {field.name}.") from None
    return result


# ---------- important / required stages ----------


def _standard_item(key: str, row: StandardDealField | None) -> dict[str, Any]:
    return {
        "key": key,
        "is_important": bool(row and row.is_important),
        "is_required": bool(row and row.is_required),
        "all_stages": row.all_stages if row else True,
        "stage_ids": sorted(stage.pk for stage in row.stages.all()) if row else [],
    }


def list_standard_fields(actor: Membership) -> list[dict[str, Any]]:
    """The 5 standard deal fields, in fixed order, with their settings."""
    rows = StandardDealField.objects.for_tenant(actor).prefetch_related("stages")
    by_key = {row.key: row for row in rows}
    return [_standard_item(key, by_key.get(key)) for key in StandardDealFieldKey.values]


@transaction.atomic
def update_standard_field(*, actor: Membership, key: str, **fields: Any) -> dict[str, Any]:
    """Set `is_important`, `is_required`, `all_stages` and/or `stage_ids` (replaces the
    set) of a standard field. The stages say where it is required."""
    _require_manager(actor)
    unknown = sorted(set(fields) - RULE_KEYS)
    if unknown:
        raise InvalidData(f"Unknown field attributes: {', '.join(unknown)}.")
    if key not in StandardDealFieldKey.values:
        raise InvalidData(f"Unknown standard field: {key}.")
    row, _ = StandardDealField.objects.get_or_create(company=actor.company, key=key)
    rule = _resolve_rule(actor, FieldEntity.DEAL, row, fields)
    row.is_important = rule["is_important"]
    row.is_required = rule["is_required"]
    row.all_stages = rule["all_stages"]
    row.save(update_fields=["is_important", "is_required", "all_stages", "updated_at"])
    row.stages.set(rule["stages"])
    return _standard_item(key, StandardDealField.objects.get(pk=row.pk))


def missing_required_fields(deal: Deal, stage: Stage) -> list[str]:
    """Names of the fields required in `stage` that are empty on `deal` (standard
    ones first, then custom fields by position). Two queries, plus one for tags."""
    required = set(
        StandardDealField.objects.for_company(stage.company_id)
        .filter(is_required=True)
        .filter(Q(all_stages=True) | Q(stages=stage))
        .values_list("key", flat=True)
    )
    empty = {
        StandardDealFieldKey.VALUE: lambda: deal.value == 0,
        StandardDealFieldKey.PERSON: lambda: deal.person_id is None,
        StandardDealFieldKey.CORPORATION: lambda: deal.corporation_id is None,
        StandardDealFieldKey.OWNER: lambda: deal.owner_id is None,
        StandardDealFieldKey.TAGS: lambda: not deal.tags.exists(),
    }
    names = [
        STANDARD_NAMES[key] for key in StandardDealFieldKey if key in required and empty[key]()
    ]
    custom = (
        FieldDefinition.objects.for_company(stage.company_id)
        .filter(entity=FieldEntity.DEAL, is_required=True)
        .filter(Q(all_stages=True) | Q(stages=stage))
        .distinct()
    )
    names += [
        name for key, name in custom.values_list("key", "name") if key not in deal.custom_fields
    ]
    return names
