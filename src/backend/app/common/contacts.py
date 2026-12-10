"""Phone/e-mail rows shared by every entity that has contacts (people, corporations).

Helpers are generic over the owner FK name (`owner_field`, e.g. "person").
"""

from collections.abc import Callable, Iterable, Sequence
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, models, transaction
from django.db.models import Q

from app.common.exceptions import Conflict, InvalidData
from app.common.phones import normalize_phone
from app.companies.models import Company


class PhoneType(models.TextChoices):
    MOBILE = "mobile", "Mobile/WhatsApp"
    WORK = "work", "Work"
    HOME = "home", "Home"
    OTHER = "other", "Other"


class EmailType(models.TextChoices):
    WORK = "work", "Work"
    PERSONAL = "personal", "Personal"
    OTHER = "other", "Other"


class ContactPoint(models.Model):
    """Copies the person's company and alive state so the DB can enforce
    "one phone/e-mail per alive person in a company". Services keep them in sync."""

    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="+")
    is_alive = models.BooleanField(default=True)
    is_primary = models.BooleanField(default=False)

    class Meta:
        abstract = True
        ordering = ["-is_primary", "pk"]  # noqa: RUF012 (Django Meta list)


def clean_phone(value: str) -> str:
    try:
        return normalize_phone(value)
    except ValueError:
        raise InvalidData(f"Invalid phone number: {value}.") from None


def clean_email(value: str) -> str:
    value = value.strip().lower()
    try:
        validate_email(value)
    except ValidationError:
        raise InvalidData(f"Invalid e-mail: {value}.") from None
    return value


def clean_rows(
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


def check_contacts_free(
    company_id: UUID,
    phones: Sequence[str],
    emails: Sequence[str],
    *,
    phone_model: type[ContactPoint],
    email_model: type[ContactPoint],
    owner_field: str,
    owner_pk: Any = None,
    label: str = "person",
) -> None:
    """Friendly pre-check naming the taken value; the DB constraints are the real guard."""
    exclude = Q(**{f"{owner_field}_id": owner_pk}) if owner_pk is not None else Q()
    alive = {"company_id": company_id, "is_alive": True}
    taken = (
        phone_model._default_manager.filter(number__in=phones, **alive)  # type: ignore[misc]  # abstract: mypy only knows ContactPoint fields
        .exclude(exclude)
        .values_list("number", flat=True)
        .first()
    )
    if taken:
        raise Conflict(f"Phone already belongs to another {label}: {taken}.")
    taken = (
        email_model._default_manager.filter(email__in=emails, **alive)  # type: ignore[misc]  # abstract: mypy only knows ContactPoint fields
        .exclude(exclude)
        .values_list("email", flat=True)
        .first()
    )
    if taken:
        raise Conflict(f"E-mail already belongs to another {label}: {taken}.")


def contacts_conflict(label: str = "person") -> Conflict:
    # A concurrent request took a value between the pre-check and the write.
    return Conflict(f"Phone or e-mail already belongs to another {label}.")


def replace_contacts(
    owner: Any,
    phones: list[dict[str, Any]] | None,
    emails: list[dict[str, Any]] | None,
    *,
    phone_model: type[ContactPoint],
    email_model: type[ContactPoint],
    owner_field: str,
    label: str = "person",
) -> None:
    """Replace the owner's phones and/or e-mails (None leaves that kind untouched)."""
    try:
        with transaction.atomic():
            for model, rows in ((phone_model, phones), (email_model, emails)):
                if rows is not None:
                    model._default_manager.filter(**{owner_field: owner}).delete()
                    model._default_manager.bulk_create(
                        model(**{owner_field: owner}, company_id=owner.company_id, **row)
                        for row in rows
                    )
    except IntegrityError:
        raise contacts_conflict(label) from None


def set_contacts_alive(
    owner: Any,
    alive: bool,
    *,
    phone_model: type[ContactPoint],
    email_model: type[ContactPoint],
    owner_field: str,
) -> None:
    for model in (phone_model, email_model):
        model._default_manager.filter(**{owner_field: owner}).update(is_alive=alive)
