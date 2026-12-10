"""Tag business rules.

For now any active member of the company can do everything; role-based
permissions will be added in a later PR. All reads go through
`for_tenant` / `get_for_tenant`.
"""

import re
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet

from app.common.exceptions import Conflict, InvalidData
from app.companies.models import Membership
from app.companies.tenancy import get_for_tenant
from app.tags.models import Tag, TagEntity

DUPLICATE_NAME = "A tag with this name already exists."
DEFAULT_COLOR = "#808080"
TAG_FIELDS = frozenset({"name", "color"})
_COLOR_RE = re.compile(r"#[0-9A-Fa-f]{6}")


def _clean_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise InvalidData("The tag name cannot be blank.")
    return name


def _clean_color(color: str) -> str:
    if not _COLOR_RE.fullmatch(color):
        raise InvalidData("color must be a hex value like #RRGGBB.")
    return color.upper()


def _name_taken(company_id: Any, entity: str, name: str, *, exclude_id: int | None = None) -> bool:
    taken = Tag.objects.for_company(company_id).filter(entity=entity, name__iexact=name)
    if exclude_id is not None:
        taken = taken.exclude(pk=exclude_id)
    return taken.exists()


def list_tags(actor: Membership, *, filters: Q | None = None) -> QuerySet[Tag]:
    return Tag.objects.for_tenant(actor).filter(filters or Q())


def get_tag(actor: Membership, tag_id: int) -> Tag:
    return get_for_tenant(Tag, actor, tag_id)


def create_tag(
    *,
    actor: Membership,
    name: str,
    color: str = DEFAULT_COLOR,
    entity: str = TagEntity.PERSON,
) -> Tag:
    name = _clean_name(name)
    color = _clean_color(color)
    if entity not in TagEntity.values:
        raise InvalidData(f"Invalid tag entity: {entity}.")
    if _name_taken(actor.company_id, entity, name):
        raise Conflict(DUPLICATE_NAME)
    try:
        with transaction.atomic():
            return Tag.objects.create(company=actor.company, name=name, color=color, entity=entity)
    except IntegrityError:
        raise Conflict(DUPLICATE_NAME) from None


def update_tag(*, actor: Membership, tag_id: int, **fields: Any) -> Tag:
    unknown = sorted(set(fields) - TAG_FIELDS)
    if unknown:
        raise InvalidData(f"Unknown or read-only tag fields: {', '.join(unknown)}.")
    tag = get_tag(actor, tag_id)
    if "name" in fields:
        fields["name"] = _clean_name(fields["name"])
        if _name_taken(tag.company_id, tag.entity, fields["name"], exclude_id=tag.pk):
            raise Conflict(DUPLICATE_NAME)
    if "color" in fields:
        fields["color"] = _clean_color(fields["color"])
    for key, value in fields.items():
        setattr(tag, key, value)
    try:
        with transaction.atomic():
            tag.save(update_fields=[*fields, "updated_at"])
    except IntegrityError:
        raise Conflict(DUPLICATE_NAME) from None
    return tag


def delete_tag(*, actor: Membership, tag_id: int) -> None:
    soft_delete_tag(get_tag(actor, tag_id))


def soft_delete_tag(tag: Tag) -> None:
    """Staff-level (no actor): used by the API and the admin."""
    tag.soft_delete()


def restore_tag(tag: Tag) -> None:
    """Staff-level: bring a deleted tag back unless its name has been reused."""
    if tag.deleted_at is not None and _name_taken(tag.company_id, tag.entity, tag.name):
        raise Conflict(DUPLICATE_NAME)
    tag.restore()
