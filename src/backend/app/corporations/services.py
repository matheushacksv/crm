"""Corporation business rules.

For now any active member of the company can do everything; role-based
permissions will be added in a later PR. All reads go through
`for_tenant` / `get_for_tenant`.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, QuerySet
from django.utils import timezone

from app.common import contacts
from app.common.contacts import EmailType, PhoneType
from app.common.exceptions import Conflict, InvalidData, NotFound
from app.companies.models import Membership
from app.corporations.cnpj import clean_cnpj, is_valid_cnpj
from app.corporations.models import (
    BrazilianState,
    Corporation,
    CorporationEmail,
    CorporationPhone,
)
from app.customfields.models import FieldEntity
from app.customfields.services import clean_values
from app.people import services as people_services
from app.tags.models import Tag, TagEntity

DUPLICATE_CNPJ = "A corporation with this CNPJ already exists."
TEXT_FIELDS = ("segment", "street", "number", "complement", "neighborhood", "city")
CORPORATION_FIELDS = frozenset(
    {
        "name",
        "cnpj",
        "website",
        "zip_code",
        "state",
        "owner_id",
        "tag_ids",
        "phones",
        "emails",
        "custom_fields",
        *TEXT_FIELDS,
    }
)


def _clean_name(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise InvalidData("The corporation name cannot be blank.")
    return name


def _clean_cnpj(cnpj: str) -> str:
    cnpj = clean_cnpj(cnpj)
    if cnpj and not is_valid_cnpj(cnpj):
        raise InvalidData("Invalid CNPJ.")
    return cnpj


def _clean_website(website: str) -> str:
    website = website.strip()
    if not website:
        return ""
    if "://" not in website:
        website = f"https://{website}"
    try:
        URLValidator(schemes=["http", "https"])(website)
    except ValidationError:
        raise InvalidData("Invalid website.") from None
    return website


def _clean_zip_code(zip_code: str) -> str:
    zip_code = re.sub(r"\D", "", zip_code)
    if zip_code and len(zip_code) != 8:
        raise InvalidData("Invalid ZIP code.")
    return zip_code


def _clean_state(state: str) -> str:
    state = state.strip().upper()
    if state and state not in BrazilianState.values:
        raise InvalidData("Invalid state.")
    return state


_CLEANERS = {
    "name": _clean_name,
    "cnpj": _clean_cnpj,
    "website": _clean_website,
    "zip_code": _clean_zip_code,
    "state": _clean_state,
    **dict.fromkeys(TEXT_FIELDS, str.strip),
}


def _clean_fields(fields: dict[str, Any]) -> dict[str, Any]:
    """Normalize the plain columns present in `fields` (others are ignored)."""
    return {k: _CLEANERS[k](v) for k, v in fields.items() if k in _CLEANERS}


def _cnpj_taken(company_id: UUID, cnpj: str, *, exclude_id: int | None = None) -> bool:
    if not cnpj:
        return False
    qs = Corporation.objects.for_company(company_id).filter(cnpj=cnpj)
    return qs.exclude(Q(pk=exclude_id)).exists()


def _check_owner(actor: Membership, owner_id: int | None) -> None:
    if owner_id is None:
        return
    is_member = Membership.objects.active().filter(company_id=actor.company_id, user_id=owner_id)
    if not is_member.exists():
        raise InvalidData("Owner must be an active member of this company.")


def _check_tags(actor: Membership, tag_ids: Iterable[int]) -> list[int]:
    ids = set(tag_ids)
    corp_tags = Tag.objects.for_tenant(actor).filter(entity=TagEntity.CORPORATION, pk__in=ids)
    found = set(corp_tags.values_list("pk", flat=True))
    if ids - found:
        raise InvalidData(f"Unknown tag ids: {', '.join(map(str, sorted(ids - found)))}.")
    return sorted(ids)


def _check_contacts_free(
    company_id: UUID,
    phones: Sequence[str],
    emails: Sequence[str],
    *,
    corporation: Corporation | None,
) -> None:
    contacts.check_contacts_free(
        company_id,
        phones,
        emails,
        phone_model=CorporationPhone,
        email_model=CorporationEmail,
        owner_field="corporation",
        owner_pk=corporation.pk if corporation else None,
        label="corporation",
    )


def _replace_contacts(corporation: Corporation, phones, emails) -> None:
    contacts.replace_contacts(
        corporation,
        phones,
        emails,
        phone_model=CorporationPhone,
        email_model=CorporationEmail,
        owner_field="corporation",
        label="corporation",
    )


def _set_contacts_alive(corporation: Corporation, alive: bool) -> None:
    contacts.set_contacts_alive(
        corporation,
        alive,
        phone_model=CorporationPhone,
        email_model=CorporationEmail,
        owner_field="corporation",
    )


def _queryset(actor: Membership) -> QuerySet[Corporation]:
    return (
        Corporation.objects.for_tenant(actor)
        .select_related("owner")
        .prefetch_related("phones", "emails", "tags")
        # distinct=True: phone/e-mail search joins would otherwise multiply the count
        .annotate(
            people_count=Count("people", filter=Q(people__deleted_at__isnull=True), distinct=True)
        )
    )


def list_corporations(actor: Membership, *, filters: Q | None = None) -> QuerySet[Corporation]:
    qs = _queryset(actor)
    # distinct: searching across phones/emails joins would otherwise repeat a corporation
    qs = qs.filter(filters) if filters is not None else qs
    return qs.distinct()


def get_corporation(actor: Membership, corporation_id: int) -> Corporation:
    corporation = _queryset(actor).filter(pk=corporation_id).first()
    if corporation is None:
        raise NotFound("Corporation not found.")
    return corporation


def _save(corporation: Corporation) -> None:
    try:
        with transaction.atomic():
            corporation.save()
    except IntegrityError:
        raise Conflict(DUPLICATE_CNPJ) from None


@transaction.atomic
def create_corporation(
    *,
    actor: Membership,
    name: str,
    cnpj: str = "",
    website: str = "",
    segment: str = "",
    zip_code: str = "",
    street: str = "",
    number: str = "",
    complement: str = "",
    neighborhood: str = "",
    city: str = "",
    state: str = "",
    owner_id: int | None = None,
    tag_ids: Iterable[int] = (),
    phones: Iterable[dict[str, Any]] = (),
    emails: Iterable[dict[str, Any]] = (),
    custom_fields: Mapping[str, Any] | None = None,
) -> Corporation:
    columns = _clean_fields(
        {
            "name": name,
            "cnpj": cnpj,
            "website": website,
            "segment": segment,
            "zip_code": zip_code,
            "street": street,
            "number": number,
            "complement": complement,
            "neighborhood": neighborhood,
            "city": city,
            "state": state,
        }
    )
    if _cnpj_taken(actor.company_id, columns["cnpj"]):
        raise Conflict(DUPLICATE_CNPJ)
    owner_id = owner_id if owner_id is not None else actor.user_id
    _check_owner(actor, owner_id)
    tags = _check_tags(actor, tag_ids)
    phone_rows = contacts.clean_rows(phones, "number", contacts.clean_phone, PhoneType)
    email_rows = contacts.clean_rows(emails, "email", contacts.clean_email, EmailType)
    _check_contacts_free(
        actor.company_id,
        [p["number"] for p in phone_rows],
        [e["email"] for e in email_rows],
        corporation=None,
    )
    corporation = Corporation(
        company=actor.company,
        owner_id=owner_id,
        custom_fields=clean_values(actor, FieldEntity.CORPORATION, custom_fields or {}),
        **columns,
    )
    _save(corporation)
    corporation.tags.set(tags)
    _replace_contacts(corporation, phone_rows, email_rows)
    return get_corporation(actor, corporation.pk)


@transaction.atomic
def update_corporation(*, actor: Membership, corporation_id: int, **fields: Any) -> Corporation:
    unknown = sorted(set(fields) - CORPORATION_FIELDS)
    if unknown:
        raise InvalidData(f"Unknown or read-only corporation fields: {', '.join(unknown)}.")
    corporation = get_corporation(actor, corporation_id)
    for key, value in _clean_fields(fields).items():
        setattr(corporation, key, value)
    if "cnpj" in fields and _cnpj_taken(
        corporation.company_id, corporation.cnpj, exclude_id=corporation.pk
    ):
        raise Conflict(DUPLICATE_CNPJ)
    if "owner_id" in fields:
        _check_owner(actor, fields["owner_id"])
        corporation.owner_id = fields["owner_id"]
    if "custom_fields" in fields:
        corporation.custom_fields = clean_values(
            actor,
            FieldEntity.CORPORATION,
            fields["custom_fields"],
            current=corporation.custom_fields,
        )
    tags = _check_tags(actor, fields["tag_ids"]) if "tag_ids" in fields else None
    phones = emails = None
    if "phones" in fields:
        phones = contacts.clean_rows(fields["phones"], "number", contacts.clean_phone, PhoneType)
    if "emails" in fields:
        emails = contacts.clean_rows(fields["emails"], "email", contacts.clean_email, EmailType)
    _check_contacts_free(
        corporation.company_id,
        [p["number"] for p in phones or []],
        [e["email"] for e in emails or []],
        corporation=corporation,
    )
    _save(corporation)
    if tags is not None:
        corporation.tags.set(tags)
    _replace_contacts(corporation, phones, emails)
    return get_corporation(actor, corporation.pk)


MAX_BULK = 1000


def select_corporations(
    actor: Membership, *, ids: Iterable[int] | None = None, exclude_ids: Iterable[int] = ()
) -> QuerySet[Corporation]:
    """The corporations a bulk action targets: explicit `ids` (all must be live corporations
    of the company, else NotFound) or everything in the list minus `exclude_ids`."""
    if ids is not None:
        wanted = set(ids)
        qs = list_corporations(actor).filter(pk__in=wanted)
        if wanted - set(qs.values_list("pk", flat=True)):
            raise NotFound("Corporation not found.")
        return qs
    return list_corporations(actor).exclude(pk__in=exclude_ids)


def _bulk_pks(corporations: QuerySet[Corporation]) -> list[int]:
    ordered = corporations.order_by("pk").values_list("pk", flat=True)
    pks = list(dict.fromkeys(ordered[: MAX_BULK + 1]))
    if len(pks) > MAX_BULK:
        raise InvalidData(f"Too many corporations at once (max {MAX_BULK}).")
    return pks


def _tag_ids(actor: Membership, corporation_id: int, change: Mapping[str, Any]) -> list[int]:
    ids = set(change["ids"])
    current = {t.pk for t in get_corporation(actor, corporation_id).tags.all()}
    return sorted({"add": current | ids, "remove": current - ids, "replace": ids}[change["mode"]])


# shortcut: one update_corporation per corporation (N queries each); batch it if bulk is slow.
@transaction.atomic
def bulk_update_corporations(
    *, actor: Membership, corporations: QuerySet[Corporation], changes: Mapping[str, Any]
) -> int:
    """All or nothing: the first corporation that fails undoes the rest."""
    pks = _bulk_pks(corporations)
    fields = {k: v for k, v in changes.items() if k != "tags"}
    for pk in pks:
        tags = changes.get("tags")
        extra = {"tag_ids": _tag_ids(actor, pk, tags)} if tags is not None else {}
        update_corporation(actor=actor, corporation_id=pk, **fields, **extra)
    return len(pks)


@transaction.atomic
def bulk_delete_corporations(*, actor: Membership, corporations: QuerySet[Corporation]) -> int:
    pks = _bulk_pks(corporations)
    for pk in pks:
        delete_corporation(actor=actor, corporation_id=pk)
    return len(pks)


def delete_corporation(*, actor: Membership, corporation_id: int) -> None:
    soft_delete_corporation(get_corporation(actor, corporation_id))


@transaction.atomic
def soft_delete_corporation(corporation: Corporation) -> None:
    """Staff-level (no actor): used by the API and the admin. Frees the corporation's
    phones/e-mails for other corporations. Linked people share the same timestamp
    (see `people_services.detach_corporation_people`)."""
    now = timezone.now()
    Corporation.all_objects.filter(pk=corporation.pk).update(deleted_at=now, updated_at=now)
    corporation.deleted_at = now
    corporation.updated_at = now
    _set_contacts_alive(corporation, False)
    people_services.detach_corporation_people(corporation, now)


@transaction.atomic
def restore_corporation(corporation: Corporation) -> None:
    """Staff-level: bring a deleted corporation back unless CNPJ/phones/e-mails were reused,
    together with the people deleted with it (any conflict rolls everything back)."""
    deleted_at = corporation.deleted_at
    if corporation.deleted_at is not None:
        if _cnpj_taken(corporation.company_id, corporation.cnpj, exclude_id=corporation.pk):
            raise Conflict(DUPLICATE_CNPJ)
        _check_contacts_free(
            corporation.company_id,
            [p.number for p in corporation.phones.all()],
            [e.email for e in corporation.emails.all()],
            corporation=corporation,
        )
    try:
        with transaction.atomic():
            _set_contacts_alive(corporation, True)
    except IntegrityError:
        raise contacts.contacts_conflict("corporation") from None
    corporation.restore()
    if deleted_at is not None:
        people_services.restore_corporation_people(corporation, deleted_at)
