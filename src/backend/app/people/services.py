"""Person business rules.

For now any active member of the company can do everything; role-based
permissions will be added in a later PR. All reads go through
`for_tenant` / `get_for_tenant`.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet

from app.common import contacts
from app.common.contacts import EmailType, PhoneType
from app.common.exceptions import Conflict, InvalidData, NotFound
from app.companies.models import Membership
from app.corporations.models import Corporation
from app.customfields.models import FieldEntity
from app.customfields.services import clean_values
from app.people.cpf import is_valid_cpf
from app.people.models import Person, PersonEmail, PersonPhone
from app.tags.models import Tag, TagEntity

DUPLICATE_CPF = "A person with this CPF already exists."
PERSON_FIELDS = frozenset(
    {"name", "cpf", "owner_id", "corporation_id", "tag_ids", "phones", "emails", "custom_fields"}
)


def _clean_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise InvalidData("The person name cannot be blank.")
    return name


def _clean_cpf(cpf: str) -> str:
    cpf = re.sub(r"\D", "", cpf)
    if cpf and not is_valid_cpf(cpf):
        raise InvalidData("Invalid CPF.")
    return cpf


def _cpf_taken(company_id: UUID, cpf: str, *, exclude_id: int | None = None) -> bool:
    if not cpf:
        return False
    return Person.objects.for_company(company_id).filter(cpf=cpf).exclude(Q(pk=exclude_id)).exists()


def _check_owner(actor: Membership, owner_id: int | None) -> None:
    if owner_id is None:
        return
    is_member = Membership.objects.active().filter(company_id=actor.company_id, user_id=owner_id)
    if not is_member.exists():
        raise InvalidData("Owner must be an active member of this company.")


def _check_corporation(actor: Membership, corporation_id: int | None) -> None:
    if corporation_id is None:
        return
    if not Corporation.objects.for_tenant(actor).filter(pk=corporation_id).exists():
        raise InvalidData("Unknown corporation.")


def _check_tags(actor: Membership, tag_ids: Iterable[int]) -> list[int]:
    ids = set(tag_ids)
    person_tags = Tag.objects.for_tenant(actor).filter(entity=TagEntity.PERSON, pk__in=ids)
    found = set(person_tags.values_list("pk", flat=True))
    if ids - found:
        raise InvalidData(f"Unknown tag ids: {', '.join(map(str, sorted(ids - found)))}.")
    return sorted(ids)


def _check_contacts_free(
    company_id: UUID, phones: Sequence[str], emails: Sequence[str], *, person: Person | None
) -> None:
    contacts.check_contacts_free(
        company_id,
        phones,
        emails,
        phone_model=PersonPhone,
        email_model=PersonEmail,
        owner_field="person",
        owner_pk=person.pk if person else None,
    )


def _replace_contacts(person: Person, phones, emails) -> None:
    contacts.replace_contacts(
        person,
        phones,
        emails,
        phone_model=PersonPhone,
        email_model=PersonEmail,
        owner_field="person",
    )


def _set_contacts_alive(person: Person, alive: bool) -> None:
    contacts.set_contacts_alive(
        person, alive, phone_model=PersonPhone, email_model=PersonEmail, owner_field="person"
    )


def _queryset(actor: Membership) -> QuerySet[Person]:
    return (
        Person.objects.for_tenant(actor)
        .select_related("owner", "corporation")
        .prefetch_related("phones", "emails", "tags")
    )


def list_people(actor: Membership, *, filters: Q | None = None) -> QuerySet[Person]:
    qs = _queryset(actor)
    # distinct: searching across phones/emails joins would otherwise repeat a person
    qs = qs.filter(filters) if filters is not None else qs
    return qs.distinct()


def get_person(actor: Membership, person_id: int) -> Person:
    person = _queryset(actor).filter(pk=person_id).first()
    if person is None:
        raise NotFound("Person not found.")
    return person


def _save(person: Person) -> None:
    try:
        with transaction.atomic():
            person.save()
    except IntegrityError:
        raise Conflict(DUPLICATE_CPF) from None


@transaction.atomic
def create_person(
    *,
    actor: Membership,
    name: str,
    cpf: str = "",
    owner_id: int | None = None,
    corporation_id: int | None = None,
    tag_ids: Iterable[int] = (),
    phones: Iterable[dict[str, Any]] = (),
    emails: Iterable[dict[str, Any]] = (),
    custom_fields: Mapping[str, Any] | None = None,
) -> Person:
    name = _clean_name(name)
    cpf = _clean_cpf(cpf)
    if _cpf_taken(actor.company_id, cpf):
        raise Conflict(DUPLICATE_CPF)
    owner_id = owner_id if owner_id is not None else actor.user_id
    _check_owner(actor, owner_id)
    _check_corporation(actor, corporation_id)
    tags = _check_tags(actor, tag_ids)
    phone_rows = contacts.clean_rows(phones, "number", contacts.clean_phone, PhoneType)
    email_rows = contacts.clean_rows(emails, "email", contacts.clean_email, EmailType)
    _check_contacts_free(
        actor.company_id,
        [p["number"] for p in phone_rows],
        [e["email"] for e in email_rows],
        person=None,
    )
    person = Person(
        company=actor.company,
        name=name,
        cpf=cpf,
        owner_id=owner_id,
        corporation_id=corporation_id,
        custom_fields=clean_values(actor, FieldEntity.PERSON, custom_fields or {}),
    )
    _save(person)
    person.tags.set(tags)
    _replace_contacts(person, phone_rows, email_rows)
    return get_person(actor, person.pk)


@transaction.atomic
def update_person(*, actor: Membership, person_id: int, **fields: Any) -> Person:
    unknown = sorted(set(fields) - PERSON_FIELDS)
    if unknown:
        raise InvalidData(f"Unknown or read-only person fields: {', '.join(unknown)}.")
    person = get_person(actor, person_id)
    if "name" in fields:
        person.name = _clean_name(fields["name"])
    if "cpf" in fields:
        person.cpf = _clean_cpf(fields["cpf"])
        if _cpf_taken(person.company_id, person.cpf, exclude_id=person.pk):
            raise Conflict(DUPLICATE_CPF)
    if "owner_id" in fields:
        _check_owner(actor, fields["owner_id"])
        person.owner_id = fields["owner_id"]
    if "corporation_id" in fields:
        _check_corporation(actor, fields["corporation_id"])
        person.corporation_id = fields["corporation_id"]
    if "custom_fields" in fields:
        person.custom_fields = clean_values(
            actor, FieldEntity.PERSON, fields["custom_fields"], current=person.custom_fields
        )
    tags = _check_tags(actor, fields["tag_ids"]) if "tag_ids" in fields else None
    phones = emails = None
    if "phones" in fields:
        phones = contacts.clean_rows(fields["phones"], "number", contacts.clean_phone, PhoneType)
    if "emails" in fields:
        emails = contacts.clean_rows(fields["emails"], "email", contacts.clean_email, EmailType)
    _check_contacts_free(
        person.company_id,
        [p["number"] for p in phones or []],
        [e["email"] for e in emails or []],
        person=person,
    )
    _save(person)
    if tags is not None:
        person.tags.set(tags)
    _replace_contacts(person, phones, emails)
    return get_person(actor, person.pk)


MAX_BULK = 1000


def select_people(
    actor: Membership, *, ids: Iterable[int] | None = None, exclude_ids: Iterable[int] = ()
) -> QuerySet[Person]:
    """The people a bulk action targets: explicit `ids` (all must be live people of the
    company, else NotFound) or everything in the list minus `exclude_ids`."""
    if ids is not None:
        wanted = set(ids)
        qs = list_people(actor).filter(pk__in=wanted)
        if wanted - set(qs.values_list("pk", flat=True)):
            raise NotFound("Person not found.")
        return qs
    return list_people(actor).exclude(pk__in=exclude_ids)


def _bulk_pks(people: QuerySet[Person]) -> list[int]:
    pks = list(dict.fromkeys(people.order_by("pk").values_list("pk", flat=True)[: MAX_BULK + 1]))
    if len(pks) > MAX_BULK:
        raise InvalidData(f"Too many people at once (max {MAX_BULK}).")
    return pks


def _tag_ids(actor: Membership, person_id: int, change: Mapping[str, Any]) -> list[int]:
    ids = set(change["ids"])
    current = {t.pk for t in get_person(actor, person_id).tags.all()}
    return sorted({"add": current | ids, "remove": current - ids, "replace": ids}[change["mode"]])


# shortcut: one update_person per person (N queries each); batch it if bulk edits get slow.
@transaction.atomic
def bulk_update_people(
    *, actor: Membership, people: QuerySet[Person], changes: Mapping[str, Any]
) -> int:
    """All or nothing: the first person that fails undoes the rest."""
    pks = _bulk_pks(people)
    fields = {k: v for k, v in changes.items() if k != "tags"}
    for pk in pks:
        tags = changes.get("tags")
        extra = {"tag_ids": _tag_ids(actor, pk, tags)} if tags is not None else {}
        update_person(actor=actor, person_id=pk, **fields, **extra)
    return len(pks)


@transaction.atomic
def bulk_delete_people(*, actor: Membership, people: QuerySet[Person]) -> int:
    pks = _bulk_pks(people)
    for pk in pks:
        delete_person(actor=actor, person_id=pk)
    return len(pks)


def delete_person(*, actor: Membership, person_id: int) -> None:
    soft_delete_person(get_person(actor, person_id))


@transaction.atomic
def soft_delete_person(person: Person) -> None:
    """Staff-level (no actor): used by the API and the admin. Frees the person's
    phones/e-mails for other people."""
    person.soft_delete()
    _set_contacts_alive(person, False)


@transaction.atomic
def restore_person(person: Person) -> None:
    """Staff-level: bring a deleted person back unless CPF/phones/e-mails were reused."""
    if person.deleted_at is not None:
        if _cpf_taken(person.company_id, person.cpf, exclude_id=person.pk):
            raise Conflict(DUPLICATE_CPF)
        _check_contacts_free(
            person.company_id,
            [p.number for p in person.phones.all()],
            [e.email for e in person.emails.all()],
            person=person,
        )
    try:
        with transaction.atomic():
            _set_contacts_alive(person, True)
    except IntegrityError:
        raise contacts.contacts_conflict() from None
    person.restore()
    if (
        person.corporation_id
        and Corporation.all_objects.filter(
            pk=person.corporation_id, deleted_at__isnull=False
        ).exists()
    ):
        Person.all_objects.filter(pk=person.pk).update(corporation=None)
        person.corporation = None


def detach_corporation_people(corporation: Corporation, now: datetime) -> None:
    """Corporation deleted: people with open deals are unlinked, the others are
    soft-deleted with `now` (and their contacts freed). Open deals are counted by
    `open_deals_count`, maintained once Deals exist."""
    linked = Person.objects.filter(corporation=corporation)
    linked.filter(open_deals_count__gt=0).update(corporation=None, updated_at=now)
    ids = list(linked.values_list("pk", flat=True))
    Person.objects.filter(pk__in=ids).update(deleted_at=now, updated_at=now)
    for model in (PersonPhone, PersonEmail):
        model.objects.filter(person_id__in=ids).update(is_alive=False)


def restore_corporation_people(corporation: Corporation, deleted_at: datetime) -> None:
    """Restore the people deleted together with the corporation (same timestamp)."""
    for person in Person.all_objects.filter(corporation=corporation, deleted_at=deleted_at):
        try:
            restore_person(person)
        except Conflict as exc:
            raise Conflict(f"Cannot restore person '{person.name}': {exc.detail}") from None
