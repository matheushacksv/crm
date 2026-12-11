import importlib

import pytest
from django.apps import apps
from django.urls import reverse

from app.activities import services
from app.activities.models import ActivityType
from app.companies import services as company_services
from app.companies.models import Company
from app.companies.tests.test_admin import inline_data

pytestmark = pytest.mark.django_db

migration = importlib.import_module(
    "app.activities.migrations.0002_default_types_for_existing_companies"
)
EXPECTED = [t[0] for t in services.DEFAULT_TYPES]


def names(company):
    return [t.name for t in ActivityType.objects.for_company(company)]


def test_create_company_seeds_six_types_in_order(user):
    membership = company_services.create_company(owner=user, name="Acme")
    assert names(membership.company) == EXPECTED
    assert len(EXPECTED) == 6


def test_admin_add_page_seeds_types(admin_client):
    data = {"name": "Initech", "is_active": "on", **inline_data("memberships", [], 0)}
    assert admin_client.post(reverse("admin:companies_company_add"), data).status_code == 302
    assert names(Company.objects.get(name="Initech")) == EXPECTED


def test_admin_edit_does_not_seed(admin_client, company):
    from app.companies.tests.test_admin import post_company

    post_company(admin_client, company, [], initial=0, name="Acme Corp")
    assert names(company) == []


def test_frozen_defaults_match_the_service():
    assert tuple((n, str(i)) for n, i in services.DEFAULT_TYPES) == migration.TYPES


def test_migration_seeds_only_companies_without_types(company):
    seeded = Company.objects.create(name="Has types")
    services.create_default_activity_types(seeded)
    migration.seed_default_types(apps, None)
    assert names(seeded) == EXPECTED
    assert names(company) == EXPECTED
