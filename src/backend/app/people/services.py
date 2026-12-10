"""Person business rules.

For now any active member of the company can do everything; role-based
permissions will be added in a later PR. All reads go through
`for_tenant` / `get_for_tenant`.
"""

import re
from collections.abc import Callable, Iterable, Sequence
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet

from app.common.exceptions import Conflict, InvalidData, NotFound
from app.companies.models import Membership
from app.people.cpf import is_valid_cpf
from app.people.models import EmailType, Person, PersonEmail, PersonPhone, PhoneType
from app.people.phones import normalize_phone
from app.tags.models import Tag, TagEntity

DUPLICATE_CPF = "A person with this CPF already exists."
PERSON_FIELDS = frozenset({"name", "cpf", "owner_id", "tag_ids", "phones", "emails"})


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


def _check_tags(actor: Membership, tag_ids: Iterable[int]) -> list[int]:
    ids = set(tag_ids)
    person_tags = Tag.objects.for_tenant(actor).filter(entity=TagEntity.PERSON, pk__in=ids)
    found = set(person_tags.values_list("pk", flat=True))
    if ids - found:
        raise InvalidData(f"Unknown tag ids: {', '.join(map(str, sorted(ids - found)))}.")
    return sorted(ids)


def _clean_phone(value: str) -> str:
    try:
        return normalize_phone(value)
    except ValueError:
        raise InvalidData(f"Invalid phone number: {value}.") from None


def _clean_email(value: str) -> str:
    value = value.strip().lower()
    try:
        validate_email(value)
    except ValidationError:
        raise InvalidData(f"Invalid e-mail: {value}.") from None
    return value


def _clean_rows(
    rows: Iterable[dict[str, Any]],
    key: str,
    clean: Callable[[str], str],
    choices: type[PhoneType] | type[EmailType],
) -> list[dict[str, Any]]:
    """Normalize phone/e-mail rows; enforce uniqueness and one primary."""
    cleaned = [
        {
            key: clean(row[key]),
            "type": row.get("type") or choices.values[0],
            "is_primary": bool(row.get("is_primary", False)),
        }
        for row in rows
    ]
    values = [row[key] for row in cleaned]
    if len(values) != len(set(values)):
        raise InvalidData(f"Duplicate {key} in the payload.")
    bad = {str(row["type"]) for row in cleaned} - set(choices.values)
    if bad:
        raise InvalidData(f"Invalid {key} type: {', '.join(sorted(bad))}.")
    primaries = [row for row in cleaned if row["is_primary"]]
    if len(primaries) > 1:
        raise InvalidData(f"Only one {key} can be primary.")
    if cleaned and not primaries:
        cleaned[0]["is_primary"] = True
    return cleaned


def _check_contacts_free(
    company_id: UUID, phones: Sequence[str], emails: Sequence[str], *, person: Person | None
) -> None:
    """Friendly pre-check naming the taken value; the DB constraints are the real guard."""
    exclude = Q(person_id=person.pk) if person else Q()
    alive = {"company_id": company_id, "is_alive": True}
    taken = (
        PersonPhone.objects.filter(number__in=phones, **alive)
        .exclude(exclude)
        .values_list("number", flat=True)
        .first()
    )
    if taken:
        raise Conflict(f"Phone already belongs to another person: {taken}.")
    taken = (
        PersonEmail.objects.filter(email__in=emails, **alive)
        .exclude(exclude)
        .values_list("email", flat=True)
        .first()
    )
    if taken:
        raise Conflict(f"E-mail already belongs to another person: {taken}.")


def _contacts_conflict() -> Conflict:
    # A concurrent request took a value between the pre-check and the write.
    return Conflict("Phone or e-mail already belongs to another person.")


def _replace_contacts(person: Person, phones, emails) -> None:
    try:
        with transaction.atomic():
            if phones is not None:
                person.phones.all().delete()
                PersonPhone.objects.bulk_create(
                    PersonPhone(person=person, company_id=person.company_id, **p) for p in phones
                )
            if emails is not None:
                person.emails.all().delete()
                PersonEmail.objects.bulk_create(
                    PersonEmail(person=person, company_id=person.company_id, **e) for e in emails
                )
    except IntegrityError:
        raise _contacts_conflict() from None


def _set_contacts_alive(person: Person, alive: bool) -> None:
    PersonPhone.objects.filter(person=person).update(is_alive=alive)
    PersonEmail.objects.filter(person=person).update(is_alive=alive)


def _queryset(actor: Membership) -> QuerySet[Person]:
    return (
        Person.objects.for_tenant(actor)
        .select_related("owner")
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
    tag_ids: Iterable[int] = (),
    phones: Iterable[dict[str, Any]] = (),
    emails: Iterable[dict[str, Any]] = (),
) -> Person:
    name = _clean_name(name)
    cpf = _clean_cpf(cpf)
    if _cpf_taken(actor.company_id, cpf):
        raise Conflict(DUPLICATE_CPF)
    owner_id = owner_id if owner_id is not None else actor.user_id
    _check_owner(actor, owner_id)
    tags = _check_tags(actor, tag_ids)
    phone_rows = _clean_rows(phones, "number", _clean_phone, PhoneType)
    email_rows = _clean_rows(emails, "email", _clean_email, EmailType)
    _check_contacts_free(
        actor.company_id,
        [p["number"] for p in phone_rows],
        [e["email"] for e in email_rows],
        person=None,
    )
    person = Person(company=actor.company, name=name, cpf=cpf, owner_id=owner_id)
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
    tags = _check_tags(actor, fields["tag_ids"]) if "tag_ids" in fields else None
    phones = emails = None
    if "phones" in fields:
        phones = _clean_rows(fields["phones"], "number", _clean_phone, PhoneType)
    if "emails" in fields:
        emails = _clean_rows(fields["emails"], "email", _clean_email, EmailType)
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
        raise _contacts_conflict() from None
    person.restore()
