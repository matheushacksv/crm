from datetime import UTC, datetime

import pytest
from django.db.models import F, Q
from django.db.models.functions import Lower

from api.listing import StableOrdering
from app.common.filters import TenantFilter
from app.companies.models import Company, Membership

ALIASES = {"name": Lower("company__name"), "created_at": "company__created_at"}
NAME_ASC = Lower("company__name").asc(nulls_last=True)
NAME_DESC = Lower("company__name").desc(nulls_last=True)
CREATED_DESC = F("company__created_at").desc(nulls_last=True)


def order_by(ordering: StableOrdering, value: str | None) -> tuple:
    qs = ordering.ordering_queryset(Membership.objects.all(), ordering.Input(ordering=value))
    return qs.query.order_by


class TestStableOrdering:
    def test_maps_public_names_and_adds_pk_tiebreaker(self):
        ordering = StableOrdering(ALIASES, default="name")
        assert order_by(ordering, "-created_at,name") == (CREATED_DESC, NAME_ASC, "pk")

    @pytest.mark.parametrize("value", [None, "", "password", "-user__email"])
    def test_falls_back_to_default_for_missing_or_unknown(self, value):
        ordering = StableOrdering(ALIASES, default="-created_at")
        assert order_by(ordering, value) == (CREATED_DESC, "pk")

    def test_unknown_names_are_dropped_known_kept(self):
        ordering = StableOrdering(ALIASES, default="name")
        assert order_by(ordering, "bogus,-name") == (NAME_DESC, "pk")

    def test_default_is_the_query_param_default(self):
        ordering = StableOrdering(ALIASES, default="-created_at")
        assert ordering.Input().ordering == "-created_at"

    def test_rejects_empty_fields(self):
        with pytest.raises(ValueError, match="must not be empty"):
            StableOrdering({}, default="name")

    def test_rejects_unknown_default(self):
        with pytest.raises(ValueError, match="unknown fields"):
            StableOrdering(ALIASES, default="name,-email")

    def test_only_orders_querysets(self):
        ordering = StableOrdering(ALIASES, default="name")
        with pytest.raises(TypeError):
            ordering.ordering_queryset([Company(name="x")], ordering.Input())


class TestTenantFilter:
    def test_empty_filter_is_a_noop(self):
        assert TenantFilter().get_filter_expression() == Q()

    def test_created_range(self):
        after = datetime(2026, 1, 1, tzinfo=UTC)
        before = datetime(2026, 2, 1, tzinfo=UTC)
        expression = TenantFilter(
            created_after=after, created_before=before
        ).get_filter_expression()
        assert expression == Q(created_at__gte=after) & Q(created_at__lt=before)
