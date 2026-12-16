"""Saved filter business rules.

A filter is visible to its creator and, when `company`-wide, to every member. The
creator may always change it; owners/admins may also change company-wide ones.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from django.db import transaction
from django.db.models import Q, QuerySet

from app.common.exceptions import InvalidData, NotAllowed, NotFound
from app.companies.models import Membership
from app.deals.conditions import conditions_q
from app.filters.models import FilterFavorite, FilterScope, SavedFilter, Visibility

FILTER_FIELDS = frozenset({"name", "visibility", "conditions"})
MAX_FAVORITES = 100


def list_filters(actor: Membership, *, scope: str | None = None) -> QuerySet[SavedFilter]:
    visible = Q(visibility=Visibility.COMPANY) | Q(owner_id=actor.user_id)
    qs = SavedFilter.objects.for_tenant(actor).filter(visible).select_related("owner")
    return qs.filter(scope=scope) if scope else qs


def get_filter(actor: Membership, filter_id: int) -> SavedFilter:
    obj = list_filters(actor).filter(pk=filter_id).first()
    if obj is None:
        raise NotFound("Filter not found.")
    return obj


def _validate(actor: Membership, conditions: Mapping[str, Any]) -> None:
    conditions_q(actor, conditions)  # raises InvalidData; the Q itself is not needed


def _get_changeable(actor: Membership, filter_id: int) -> SavedFilter:
    obj = get_filter(actor, filter_id)
    is_creator = obj.owner_id == actor.user_id
    if not (is_creator or (obj.visibility == Visibility.COMPANY and actor.can_manage)):
        raise NotAllowed("Only its creator or an admin can change this filter.")
    return obj


def create_filter(
    *,
    actor: Membership,
    name: str,
    visibility: str = Visibility.PRIVATE,
    scope: str = FilterScope.FUNNEL,
    conditions: Mapping[str, Any],
) -> SavedFilter:
    _validate(actor, conditions)
    return SavedFilter.objects.create(
        company=actor.company,
        owner=actor.user,
        name=name,
        visibility=visibility,
        scope=scope,
        conditions=dict(conditions),
    )


def update_filter(*, actor: Membership, filter_id: int, **fields: Any) -> SavedFilter:
    unknown = sorted(set(fields) - FILTER_FIELDS)
    if unknown:
        raise InvalidData(f"Unknown or read-only filter fields: {', '.join(unknown)}.")
    obj = _get_changeable(actor, filter_id)
    # An admin making someone's shared filter private would hide it from everyone but its creator.
    if fields.get("visibility", obj.visibility) != obj.visibility and obj.owner_id != actor.user_id:
        raise NotAllowed("Only its creator can change who sees this filter.")
    if "conditions" in fields:
        _validate(actor, fields["conditions"])
    for key, value in fields.items():
        setattr(obj, key, value)
    obj.save(update_fields=[*fields, "updated_at"])
    return obj


def delete_filter(*, actor: Membership, filter_id: int) -> None:
    soft_delete_filter(_get_changeable(actor, filter_id))


def soft_delete_filter(obj: SavedFilter) -> None:
    """Staff-level (no actor): used by the API and the admin."""
    obj.soft_delete()


def restore_filter(obj: SavedFilter) -> None:
    obj.restore()


def list_favorites(actor: Membership) -> list[str]:
    return list(
        FilterFavorite.objects.filter(membership=actor)
        .order_by("created_at", "pk")
        .values_list("key", flat=True)
    )


@transaction.atomic
def set_favorites(*, actor: Membership, keys: Sequence[str]) -> list[str]:
    unique = list(dict.fromkeys(keys))
    if len(unique) > MAX_FAVORITES:
        raise InvalidData(f"At most {MAX_FAVORITES} favorites.")
    FilterFavorite.objects.filter(membership=actor).delete()
    FilterFavorite.objects.bulk_create([FilterFavorite(membership=actor, key=k) for k in unique])
    return list_favorites(actor)
