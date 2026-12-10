import uuid

import pytest
from django.core.exceptions import ValidationError
from django.db import connection, models
from django.test.utils import isolate_apps

from app.accounts.models import User
from app.common.exceptions import NotFound
from app.companies.models import Company
from app.companies.tenancy import TenantModel, get_for_tenant

pytestmark = pytest.mark.django_db


@pytest.fixture
def crm_models(db):
    """Two throwaway tenant models (Contact <- Deal), created only for the test."""
    with isolate_apps("app.companies"):

        class Contact(TenantModel):
            name = models.CharField(max_length=50)

            class Meta:
                app_label = "companies"

        class Deal(TenantModel):
            title = models.CharField(max_length=50)
            contact = models.ForeignKey(Contact, null=True, on_delete=models.CASCADE)
            owner = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)

            class Meta:
                app_label = "companies"

        with connection.schema_editor() as editor:
            editor.create_model(Contact)
            editor.create_model(Deal)
        yield Contact, Deal


@pytest.fixture
def globex(db) -> Company:
    return Company.objects.create(name="Globex")


class TestQuerySet:
    def test_for_company_accepts_instance_or_id(self, crm_models, company, globex):
        Contact, _ = crm_models
        mine = Contact.objects.create(company=company, name="Ana")
        Contact.objects.create(company=globex, name="Bob")
        assert list(Contact.objects.for_company(company)) == [mine]
        assert list(Contact.objects.for_company(company.pk)) == [mine]

    def test_for_tenant_scopes_to_actor_company(self, crm_models, team, globex):
        Contact, _ = crm_models
        mine = Contact.objects.create(company=team["member"].company, name="Ana")
        Contact.objects.create(company=globex, name="Bob")
        assert list(Contact.objects.for_tenant(team["member"])) == [mine]

    def test_timestamps(self, crm_models, company):
        Contact, _ = crm_models
        contact = Contact.objects.create(company=company, name="Ana")
        assert contact.created_at
        assert contact.updated_at


class TestGetForTenant:
    def test_returns_own_record(self, crm_models, team):
        Contact, _ = crm_models
        contact = Contact.objects.create(company=team["owner"].company, name="Ana")
        assert get_for_tenant(Contact, team["member"], contact.pk) == contact

    def test_other_tenant_record_is_not_found(self, crm_models, team, globex):
        Contact, _ = crm_models
        foreign = Contact.objects.create(company=globex, name="Bob")
        with pytest.raises(NotFound, match="Contact not found"):
            get_for_tenant(Contact, team["owner"], foreign.pk)

    def test_unknown_id_is_not_found(self, crm_models, team):
        Contact, _ = crm_models
        with pytest.raises(NotFound):
            get_for_tenant(Contact, team["owner"], 999_999)


class TestCrossTenantGuard:
    def test_same_company_relation_is_saved(self, crm_models, company, user):
        Contact, Deal = crm_models
        contact = Contact.objects.create(company=company, name="Ana")
        deal = Deal.objects.create(company=company, title="Big", contact=contact, owner=user)
        assert deal.pk is not None

    def test_relation_to_other_company_is_rejected_on_save(self, crm_models, company, globex):
        Contact, Deal = crm_models
        foreign = Contact.objects.create(company=globex, name="Bob")
        with pytest.raises(ValidationError) as exc:
            Deal.objects.create(company=company, title="Leak", contact=foreign)
        assert "contact" in exc.value.message_dict
        assert not Deal.objects.exists()

    def test_relation_to_other_company_is_rejected_on_full_clean(self, crm_models, company, globex):
        Contact, Deal = crm_models
        foreign = Contact.objects.create(company=globex, name="Bob")
        deal = Deal(company=company, title="Leak", contact=foreign)
        with pytest.raises(ValidationError) as exc:
            deal.full_clean()
        assert "contact" in exc.value.message_dict

    def test_moving_record_to_other_company_is_rejected(self, crm_models, company, globex):
        Contact, Deal = crm_models
        contact = Contact.objects.create(company=company, name="Ana")
        deal = Deal.objects.create(company=company, title="Big", contact=contact)
        deal.company = globex
        with pytest.raises(ValidationError):
            deal.save()

    def test_null_and_non_tenant_relations_are_ignored(self, crm_models, company, user):
        _, Deal = crm_models
        deal = Deal(company=company, title="Solo", owner=user)
        assert [name for name, _ in deal.tenant_relations()] == []
        deal.save()


def test_company_id_can_be_given_as_uuid(crm_models):
    Contact, _ = crm_models
    assert Contact.objects.for_company(uuid.uuid4()).count() == 0
