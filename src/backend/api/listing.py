"""Standard list endpoint: search + ordering + pagination, one decorator.

    @route.get("", response=PaginatedResponseSchema[ThingOut])
    @listing(
        search_fields=["name", "email"],                    # ORM paths, never exposed
        ordering_fields={"name": Lower("name"), "created_at": "created_at"},  # public -> ORM
        default_ordering="name",
    )
    def list_things(self, company_id: UUID, filters: Query[ThingFilter]):
        actor = companies_services.get_membership(self.current_user, company_id)
        return services.list_things(actor, filters=filters.get_filter_expression())

Query params: `search` (terms ANDed, each matched with icontains across fields; prefixes
`^` startswith, `=` exact), `ordering` (comma-separated public names, `-` = descending;
unknown names are ignored), `page`, `page_size`. The service must return a QuerySet.

Order text columns with `Lower(...)`: the Alpine Postgres image (musl) collates like "C",
so a plain text ordering puts every uppercase letter before any lowercase one.
"""

from collections.abc import Callable
from typing import Any

from django.db.models import F, OrderBy, QuerySet
from django.db.models.expressions import BaseExpression
from ninja import P, Query
from ninja_extra.ordering import Ordering, ordering
from ninja_extra.searching import Searching, searching

from api.pagination import paginated

OrderingTarget = str | BaseExpression


class StableOrdering(Ordering):
    """Ordering with public aliases, an explicit default and a `pk` tiebreaker.

    The tiebreaker keeps pages stable: rows sharing the ordered value never jump
    between pages. Public names decouple the API from ORM paths (`email` ->
    `user__email`); a target may also be an expression such as `Lower("name")`.
    NULLs always sort last.
    """

    def __init__(
        self,
        ordering_fields: dict[str, OrderingTarget],
        default: str,
        pass_parameter: str | None = None,
    ) -> None:
        if not ordering_fields:
            raise ValueError("ordering_fields must not be empty.")
        unknown = [f for f in default.split(",") if f.strip().lstrip("-") not in ordering_fields]
        if unknown:
            raise ValueError(f"default ordering uses unknown fields: {unknown}")
        self.aliases = ordering_fields
        self.default = default
        super().__init__(ordering_fields=list(ordering_fields), pass_parameter=pass_parameter)

    def create_input(self, ordering_fields: list[str] | None) -> type[Ordering.Input]:
        default = self.default
        allowed = ", ".join(self.aliases)
        description = f"Comma-separated; prefix '-' for descending. Allowed: {allowed}."

        class StableOrderingInput(Ordering.Input):
            ordering: Query[str | None, P(default=default, description=description)]  # type: ignore[type-arg,valid-type]

        return StableOrderingInput

    def ordering_queryset(self, items: Any, ordering_input: Ordering.Input) -> Any:
        if not isinstance(items, QuerySet):
            raise TypeError("StableOrdering only orders QuerySets.")
        public = self.get_ordering(items, ordering_input.ordering) or self.get_ordering(
            items, self.default
        )
        return items.order_by(*(self._to_order_by(name) for name in public), "pk")

    def _to_order_by(self, public_name: str) -> OrderBy:
        target = self.aliases[public_name.lstrip("-")]
        expression = F(target) if isinstance(target, str) else target
        if public_name.startswith("-"):
            return expression.desc(nulls_last=True)
        return expression.asc(nulls_last=True)


def apply_search(queryset: QuerySet[Any], search_fields: list[str], term: str | None) -> Any:
    """The same filtering `@listing` applies for `?search=`, for endpoints that select rows."""
    return Searching(search_fields=search_fields).searching_queryset(
        queryset, Searching.Input(search=term)
    )


def listing(
    *,
    search_fields: list[str],
    ordering_fields: dict[str, OrderingTarget],
    default_ordering: str,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Searching, then ordering, then pagination (same as stacking the three
    decorators with `@paginate` on top)."""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        func = searching(Searching, search_fields=search_fields)(func)
        func = ordering(StableOrdering, ordering_fields=ordering_fields, default=default_ordering)(
            func
        )
        return paginated()(func)

    return decorator
