import uuid

import pytest
from django.core.exceptions import ValidationError
from django.db import connection, models
from django.test.utils import isolate_apps

from app.accounts.models import User
from app.common.exceptions import NotFound
from app.companies.models import Company, Membership
from app.companies.tenancy import TenantModel, get_for_tenant

pytestmark = pytest.mark.django_db


@pytest.fixture
def crm_models(db):
    """Two throwaway tenant models (Contact <- Deal), created only for the test."""
    with isolate_apps("app.companies") as isolated:
        # `owner` points at settings.AUTH_USER_MODEL (a string): make the real User resolvable.
        isolated.register_model("accounts", User)

        class Contact(TenantModel):
            name = models.CharField(max_length=50)

            class Meta:
                app_label = "companies"

        class Deal(TenantModel):
            title = models.CharField(max_length=50)
            contact = models.ForeignKey(Contact, null=True, on_delete=models.CASCADE)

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
    def test_same_company_relation_is_saved(self, crm_models, company, user, make_membership):
        make_membership(user, company)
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

    def test_null_and_non_tenant_relations_are_ignored(
        self, crm_models, company, user, make_membership
    ):
        make_membership(user, company)
        _, Deal = crm_models
        deal = Deal(company=company, title="Solo", owner=user)
        assert [name for name, _ in deal.tenant_relations()] == []
        deal.save()


def test_company_id_can_be_given_as_uuid(crm_models):
    Contact, _ = crm_models
    assert Contact.objects.for_company(uuid.uuid4()).count() == 0


class TestOwner:
    def test_member_owner_is_saved(self, crm_models, team):
        Contact, _ = crm_models
        member = team["member"]
        contact = Contact.objects.create(company=member.company, name="Ana", owner=member.user)
        assert contact.owner == member.user

    def test_owner_of_other_company_is_rejected_on_save(self, crm_models, company, globex, user):
        Contact, _ = crm_models
        Membership.objects.create(user=user, company=globex)
        with pytest.raises(ValidationError) as exc:
            Contact.objects.create(company=company, name="Ana", owner=user)
        assert exc.value.message_dict == {"owner": ["Owner must be a member of this company."]}

    def test_owner_of_other_company_is_rejected_on_full_clean(self, crm_models, company, user):
        Contact, _ = crm_models
        contact = Contact(company=company, name="Ana", owner=user)
        with pytest.raises(ValidationError) as exc:
            contact.full_clean()
        assert "owner" in exc.value.message_dict

    def test_owner_error_is_merged_with_cross_tenant_errors(
        self, crm_models, company, globex, user
    ):
        Contact, Deal = crm_models
        foreign = Contact.objects.create(company=globex, name="Bob")
        with pytest.raises(ValidationError) as exc:
            Deal.objects.create(company=company, title="x", contact=foreign, owner=user)
        assert set(exc.value.message_dict) == {"contact", "owner"}

    def test_owner_is_optional(self, crm_models, company):
        Contact, _ = crm_models
        contact = Contact.objects.create(company=company, name="Ana")
        contact.full_clean()
        assert contact.owner is None

    def test_owner_is_set_null_when_user_is_deleted(self, crm_models):
        # The throwaway models live in an isolated app registry, so Django's real deletion
        # collector can't see them: assert the on_delete configuration instead.
        Contact, _ = crm_models
        field = Contact._meta.get_field("owner")
        assert field.remote_field.on_delete is models.SET_NULL
        assert field.null


class TestSoftDelete:
    def test_default_manager_hides_deleted_rows(self, crm_models, company):
        Contact, _ = crm_models
        keep = Contact.objects.create(company=company, name="Ana")
        gone = Contact.objects.create(company=company, name="Bob")
        gone.soft_delete()
        assert list(Contact.objects.all()) == [keep]

    def test_all_objects_includes_deleted_rows(self, crm_models, company):
        Contact, _ = crm_models
        Contact.objects.create(company=company, name="Ana").soft_delete()
        Contact.objects.create(company=company, name="Bob")
        assert Contact.all_objects.count() == 2

    def test_alive_and_deleted_filters(self, crm_models, company):
        Contact, _ = crm_models
        keep = Contact.objects.create(company=company, name="Ana")
        gone = Contact.objects.create(company=company, name="Bob")
        gone.soft_delete()
        assert list(Contact.all_objects.alive()) == [keep]
        assert list(Contact.all_objects.deleted()) == [gone]

    def test_queryset_soft_delete_returns_count_and_hides_rows(self, crm_models, company):
        Contact, _ = crm_models
        Contact.objects.create(company=company, name="Ana")
        Contact.objects.create(company=company, name="Bob")
        assert Contact.objects.all().soft_delete() == 2
        assert Contact.objects.count() == 0
        assert Contact.all_objects.deleted().count() == 2

    def test_instance_soft_delete_and_restore(self, crm_models, company):
        Contact, _ = crm_models
        contact = Contact.objects.create(company=company, name="Ana")
        assert not contact.is_deleted
        contact.soft_delete()
        assert contact.is_deleted
        assert contact.deleted_at is not None
        assert not Contact.objects.filter(pk=contact.pk).exists()
        contact.restore()
        assert not contact.is_deleted
        assert Contact.objects.filter(pk=contact.pk).exists()

    def test_get_for_tenant_hides_deleted_record(self, crm_models, team):
        Contact, _ = crm_models
        contact = Contact.objects.create(company=team["owner"].company, name="Ana")
        contact.soft_delete()
        with pytest.raises(NotFound):
            get_for_tenant(Contact, team["owner"], contact.pk)

    def test_for_tenant_and_for_company_exclude_deleted(self, crm_models, team):
        Contact, _ = crm_models
        company = team["owner"].company
        Contact.objects.create(company=company, name="Ana").soft_delete()
        assert not Contact.objects.for_tenant(team["owner"]).exists()
        assert not Contact.objects.for_company(company).exists()
        assert Contact.all_objects.for_tenant(team["owner"]).count() == 1


class TestOwnerWhoLeftTheCompany:
    """A member who leaves keeps owning their records until someone reassigns them."""

    @pytest.fixture
    def orphaned(self, crm_models, team):
        Contact, _ = crm_models
        member = team["member"]
        contact = Contact.objects.create(company=member.company, name="Ana", owner=member.user)
        member.delete()
        return Contact.objects.get(pk=contact.pk)

    def test_record_can_still_be_edited(self, orphaned):
        orphaned.name = "Ana Maria"
        orphaned.save()
        orphaned.full_clean()

    def test_soft_delete_and_restore_still_work(self, orphaned):
        orphaned.soft_delete()
        assert orphaned.is_deleted
        orphaned.restore()
        assert not orphaned.is_deleted

    def test_reassigning_to_a_non_member_is_rejected(self, orphaned, make_user):
        orphaned.owner = make_user("outsider@example.com")
        with pytest.raises(ValidationError) as exc:
            orphaned.save()
        assert "owner" in exc.value.message_dict

    def test_reassigning_to_a_member_works(self, orphaned, team):
        orphaned.owner = team["admin"].user
        orphaned.save()
        orphaned.refresh_from_db()
        assert orphaned.owner_id == team["admin"].user_id

    def test_soft_delete_bumps_updated_at(self, orphaned):
        before = orphaned.updated_at
        orphaned.soft_delete()
        orphaned.refresh_from_db()
        assert orphaned.updated_at > before
