import importlib

import pytest
from django.apps import apps

from app.companies import services as company_services
from app.companies.models import Company, Role
from app.deals import services
from app.deals.models import LostReason

pytestmark = pytest.mark.django_db

migration = importlib.import_module(
    "app.deals.migrations.0005_default_lost_reasons_for_existing_companies"
)


def names(company):
    return [r.name for r in LostReason.objects.filter(company=company)]


def test_defaults_are_created_in_order(company):
    created = services.create_default_lost_reasons(company)
    assert [r.name for r in created] == list(services.DEFAULT_LOST_REASONS)
    assert [r.position for r in created] == list(range(8))
    assert names(company)[0] == "Preço"
    assert names(company)[-1] == "Outro"


def test_new_company_gets_the_defaults(user):
    company = company_services.create_company(owner=user, name="Fresh").company
    assert names(company) == list(services.DEFAULT_LOST_REASONS)


def test_list_is_tenant_scoped_and_ordered(team, make_user, make_membership):
    services.create_default_lost_reasons(team["owner"].company)
    globex = Company.objects.create(name="Globex")
    other = make_membership(make_user("g@example.com"), globex, Role.OWNER)
    LostReason.objects.create(company=globex, name="Theirs")
    mine = [r.name for r in services.list_lost_reasons(team["member"])]
    assert mine == list(services.DEFAULT_LOST_REASONS)
    assert [r.name for r in services.list_lost_reasons(other)] == ["Theirs"]


def test_frozen_names_match_the_service():
    assert migration.REASONS == services.DEFAULT_LOST_REASONS


def test_migration_seeds_only_companies_without_reasons(company):
    seeded = Company.objects.create(name="Has one")
    LostReason.objects.create(company=seeded, name="Mine")
    migration.seed_default_reasons(apps, None)
    assert names(company) == list(migration.REASONS)
    assert names(seeded) == ["Mine"]
    migration.seed_default_reasons(apps, None)  # idempotent
    assert len(names(company)) == len(migration.REASONS)
