import uuid
from unittest import mock

import pytest

from app.common.exceptions import NotAllowed, NotFound
from app.companies import services
from app.companies.models import Company, Membership, Role, default_deal_card, default_deal_sidebar
from app.companies.schemas import CompanyOut
from app.pipelines.models import Pipeline

pytestmark = pytest.mark.django_db


class TestCreateCompany:
    def test_creates_company_with_owner(self, user):
        membership = services.create_company(owner=user, name="Acme")
        assert membership.company.name == "Acme"
        assert membership.user == user
        assert membership.role == Role.OWNER

    def test_seeds_the_default_pipeline(self, user):
        membership = services.create_company(owner=user, name="Acme")
        assert Pipeline.objects.for_tenant(membership).count() == 1

    def test_pipeline_failure_rolls_back_the_company(self, user):
        with (
            mock.patch.object(
                services, "create_default_pipeline", side_effect=RuntimeError("boom")
            ),
            pytest.raises(RuntimeError),
        ):
            services.create_company(owner=user, name="Acme")
        assert not Company.objects.exists()

    def test_is_atomic(self, user):
        with (
            mock.patch.object(Membership.objects, "create", side_effect=RuntimeError("boom")),
            pytest.raises(RuntimeError),
        ):
            services.create_company(owner=user, name="Acme")
        assert not Company.objects.exists()


class TestTenantResolution:
    def test_list_memberships_only_active_and_mine(self, user, make_user, make_membership):
        acme = Company.objects.create(name="Acme")
        make_membership(user, acme)
        make_membership(user, Company.objects.create(name="Old", is_active=False))
        make_membership(make_user("x@example.com"), Company.objects.create(name="Other"))
        assert [m.company for m in services.list_memberships(user)] == [acme]

    def test_get_membership(self, user, company, make_membership):
        membership = make_membership(user, company)
        assert services.get_membership(user, company.pk) == membership

    def test_get_membership_of_foreign_company_is_not_found(self, user, company):
        with pytest.raises(NotFound):
            services.get_membership(user, company.pk)

    def test_get_membership_of_unknown_company_is_not_found(self, user):
        with pytest.raises(NotFound):
            services.get_membership(user, uuid.uuid4())

    def test_list_members_of_actor_company(self, team):
        members = services.list_members(team["member"])
        assert {m.user.email for m in members} == {f"{k}@example.com" for k in team}

    def test_get_member_outside_company_is_not_found(self, team, make_user):
        outsider = make_user("out@example.com")
        with pytest.raises(NotFound):
            services.get_member(team["owner"], outsider.pk)


class TestUpdateCompany:
    @pytest.mark.parametrize("actor", ["owner", "admin"])
    def test_managers_can_update(self, team, actor):
        company = services.update_company(actor=team[actor], name="Acme Corp")
        company.refresh_from_db()
        assert company.name == "Acme Corp"

    def test_member_cannot_update(self, team, company):
        with pytest.raises(NotAllowed):
            services.update_company(actor=team["member"], name="Hacked")
        company.refresh_from_db()
        assert company.name == "Acme"

    def test_no_fields_is_noop(self, team, company):
        assert services.update_company(actor=team["owner"]).name == "Acme"


class TestDeactivateCompany:
    def test_owner_soft_deletes(self, team, company):
        services.deactivate_company(actor=team["owner"])
        company.refresh_from_db()
        assert company.is_active is False

    @pytest.mark.parametrize("actor", ["admin", "member"])
    def test_non_owner_cannot_delete(self, team, company, actor):
        with pytest.raises(NotAllowed):
            services.deactivate_company(actor=team[actor])
        company.refresh_from_db()
        assert company.is_active is True


class TestUpdateCompanyDealCard:
    def test_admin_persists_the_layout(self, team, company):
        layout = {"card": ["value"], "tooltip": []}
        services.update_company(actor=team["admin"], deal_card=layout)
        company.refresh_from_db()
        assert company.deal_card == layout

    def test_member_is_not_allowed(self, team):
        with pytest.raises(NotAllowed):
            services.update_company(actor=team["member"], deal_card={"card": [], "tooltip": []})


class TestCompanyOutDealCard:
    def test_missing_key_falls_back_to_the_default(self, team, company):
        company.deal_card = {"card": ["value"]}
        out = CompanyOut.from_orm(team["owner"])
        assert out.deal_card.card == ["value"]
        assert out.deal_card.tooltip == default_deal_card()["tooltip"]


class TestDealSidebar:
    def test_admin_persists_the_layout(self, team, company):
        layout = {"sections": ["deal"], "fields": {"deal": {"order": ["value"], "hidden": []}}}
        services.update_company(actor=team["admin"], deal_sidebar=layout)
        company.refresh_from_db()
        assert company.deal_sidebar == layout

    def test_member_is_not_allowed(self, team):
        with pytest.raises(NotAllowed):
            services.update_company(actor=team["member"], deal_sidebar={"sections": []})

    def test_missing_key_falls_back_to_the_default(self, team, company):
        company.deal_sidebar = {"sections": ["deal"]}
        out = CompanyOut.from_orm(team["owner"])
        assert out.deal_sidebar.sections == ["deal"]
        assert out.deal_sidebar.fields == default_deal_sidebar()["fields"]
