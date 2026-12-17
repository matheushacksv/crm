import pytest
from django.contrib import admin
from django.urls import reverse

from app.common.tests.admin_helpers import inline_data, membership_rows
from app.companies.admin import CompanyAdmin, MembershipAdmin
from app.companies.models import Company, Membership, Role, default_deal_card, default_deal_sidebar
from app.pipelines.models import Pipeline

pytestmark = pytest.mark.django_db

CHANGELIST = "admin:companies_company_changelist"
OWNER_LOCKED = "transferring ownership"


def change_url(company):
    return reverse("admin:companies_company_change", args=[company.pk])


def post_company(admin_client, company, rows, *, initial, **fields):
    data = {"name": company.name, "is_active": company.is_active, **fields}
    data = {k: ("on" if v is True else v) for k, v in data.items() if v is not False}
    data.update(inline_data("memberships", rows, initial))
    return admin_client.post(change_url(company), data)


def team_rows(team, changes=None):
    memberships = Membership.objects.filter(pk__in=[m.pk for m in team.values()]).order_by("pk")
    return membership_rows(memberships, parent="company", other="user", changes=changes)


class TestRegistration:
    def test_models_are_registered(self):
        assert isinstance(admin.site._registry[Company], CompanyAdmin)
        assert isinstance(admin.site._registry[Membership], MembershipAdmin)

    def test_anonymous_is_redirected_to_login(self, client):
        response = client.get(reverse(CHANGELIST))
        assert response.status_code == 302
        assert reverse("admin:login") in response.url


class TestCompanyChangelist:
    def test_shows_owner_and_member_count(self, admin_client, team):
        response = admin_client.get(reverse(CHANGELIST))
        assert response.status_code == 200
        row = response.context["cl"].result_list[0]
        assert row._owner_email == "owner@example.com"
        assert row._members_count == 5

    def test_company_without_owner_shows_dash(self, admin_client, company):
        response = admin_client.get(reverse(CHANGELIST))
        assert "—" in response.content.decode()

    @pytest.mark.parametrize("query", ["glob", "x@example.com"])
    def test_search_by_name_and_member_email(self, admin_client, make_user, make_membership, query):
        Company.objects.create(name="Acme")
        globex = Company.objects.create(name="Globex")
        make_membership(make_user("x@example.com"), globex)
        response = admin_client.get(reverse(CHANGELIST), {"q": query})
        assert [c.name for c in response.context["cl"].result_list] == ["Globex"]

    def test_search_by_exact_id(self, admin_client, company):
        Company.objects.create(name="Other")
        response = admin_client.get(reverse(CHANGELIST), {"q": str(company.pk)})
        assert list(response.context["cl"].result_list) == [company]

    def test_deactivate_and_reactivate_actions(self, admin_client, company):
        url = reverse(CHANGELIST)
        admin_client.post(url, {"action": "deactivate_companies", "_selected_action": [company.pk]})
        company.refresh_from_db()
        assert company.is_active is False
        admin_client.post(url, {"action": "reactivate_companies", "_selected_action": [company.pk]})
        company.refresh_from_db()
        assert company.is_active is True


class TestCompanyDelete:
    def test_hard_delete_is_disabled(self, admin_client, company):
        response = admin_client.get(reverse("admin:companies_company_delete", args=[company.pk]))
        assert response.status_code == 403
        assert Company.objects.filter(pk=company.pk).exists()

    def test_bulk_delete_action_is_not_offered(self, admin_client, company):
        response = admin_client.get(reverse(CHANGELIST))
        assert (
            "delete_selected"
            not in response.context["action_form"].fields["action"].choices.__repr__()
        )


class TestCompanyMembersInline:
    def test_change_page_lists_members(self, admin_client, team, company):
        response = admin_client.get(change_url(company))
        assert response.status_code == 200
        assert "owner@example.com" in response.content.decode()

    def test_adding_a_company_seeds_the_default_pipeline(self, admin_client):
        data = {"name": "Initech", "is_active": "on", **inline_data("memberships", [], 0)}
        response = admin_client.post(reverse("admin:companies_company_add"), data)
        assert response.status_code == 302
        company = Company.objects.get(name="Initech")
        assert Pipeline.objects.filter(company=company).count() == 1

    def test_editing_a_company_does_not_seed_another_pipeline(self, admin_client, company):
        post_company(admin_client, company, [], initial=0, name="Acme Corp")
        assert not Pipeline.objects.filter(company=company).exists()

    def test_saves_company_without_members(self, admin_client, company):
        response = post_company(admin_client, company, [], initial=0, name="Acme Corp")
        assert response.status_code == 302
        company.refresh_from_db()
        assert company.name == "Acme Corp"

    def test_transfer_ownership_in_one_submit(self, admin_client, team, company):
        rows = team_rows(
            team,
            {
                team["owner"].pk: {"role": Role.ADMIN},
                team["member"].pk: {"role": Role.OWNER},
            },
        )
        response = post_company(admin_client, company, rows, initial=len(rows))
        assert response.status_code == 302
        team["owner"].refresh_from_db()
        team["member"].refresh_from_db()
        assert team["owner"].role == Role.ADMIN
        assert team["member"].role == Role.OWNER

    def test_rejects_two_owners(self, admin_client, team, company):
        rows = team_rows(team, {team["admin"].pk: {"role": Role.OWNER}})
        response = post_company(admin_client, company, rows, initial=len(rows))
        assert response.status_code == 200
        assert "exactly one owner" in response.content.decode()
        team["admin"].refresh_from_db()
        assert team["admin"].role == Role.ADMIN

    def test_rejects_no_owner(self, admin_client, team, company):
        rows = team_rows(team, {team["owner"].pk: {"role": Role.ADMIN}})
        response = post_company(admin_client, company, rows, initial=len(rows))
        assert response.status_code == 200
        assert "exactly one owner" in response.content.decode()

    def test_rejects_deleting_owner(self, admin_client, team, company):
        rows = team_rows(team, {team["owner"].pk: {"DELETE": True}})
        response = post_company(admin_client, company, rows, initial=len(rows))
        assert response.status_code == 200
        assert Membership.objects.filter(pk=team["owner"].pk).exists()

    def test_removes_member_and_adds_new_one(self, admin_client, team, company, make_user):
        newcomer = make_user("new@example.com")
        rows = team_rows(team, {team["member"].pk: {"DELETE": True}})
        rows.append({"company": company.pk, "user": newcomer.pk, "role": Role.MEMBER})
        response = post_company(admin_client, company, rows, initial=len(rows) - 1)
        assert response.status_code == 302
        assert not Membership.objects.filter(pk=team["member"].pk).exists()
        assert company.memberships.filter(user=newcomer).exists()

    def test_rejects_duplicate_member(self, admin_client, team, company):
        rows = team_rows(team)
        rows.append({"company": company.pk, "user": team["member"].user_id, "role": Role.MEMBER})
        response = post_company(admin_client, company, rows, initial=len(rows) - 1)
        assert response.status_code == 200
        assert company.memberships.count() == 5


class TestMembershipAdmin:
    def test_changelist_loads(self, admin_client, team):
        response = admin_client.get(reverse("admin:companies_membership_changelist"))
        assert response.status_code == 200
        assert "owner@example.com" in response.content.decode()

    def test_cannot_demote_owner(self, admin_client, team, company):
        owner = team["owner"]
        response = admin_client.post(
            reverse("admin:companies_membership_change", args=[owner.pk]),
            {"user": owner.user_id, "company": company.pk, "role": Role.ADMIN},
        )
        assert response.status_code == 200
        assert OWNER_LOCKED in response.content.decode()
        owner.refresh_from_db()
        assert owner.role == Role.OWNER

    def test_can_change_non_owner_role(self, admin_client, team, company):
        member = team["member"]
        response = admin_client.post(
            reverse("admin:companies_membership_change", args=[member.pk]),
            {"user": member.user_id, "company": company.pk, "role": Role.ADMIN},
        )
        assert response.status_code == 302
        member.refresh_from_db()
        assert member.role == Role.ADMIN

    def test_second_owner_is_a_form_error_not_a_crash(self, admin_client, team, company, make_user):
        response = admin_client.post(
            reverse("admin:companies_membership_add"),
            {"user": make_user("new@example.com").pk, "company": company.pk, "role": Role.OWNER},
        )
        assert response.status_code == 200
        assert "already has an owner" in response.content.decode()

    def test_owner_membership_cannot_be_deleted(self, admin_client, team):
        url = reverse("admin:companies_membership_delete", args=[team["owner"].pk])
        assert admin_client.get(url).status_code == 403

    def test_non_owner_membership_can_be_deleted(self, admin_client, team):
        url = reverse("admin:companies_membership_delete", args=[team["member"].pk])
        assert admin_client.post(url, {"post": "yes"}).status_code == 302
        assert not Membership.objects.filter(pk=team["member"].pk).exists()

    def test_bulk_delete_with_owner_is_refused(self, admin_client, team):
        ids = [team["owner"].pk, team["member"].pk]
        response = admin_client.post(
            reverse("admin:companies_membership_changelist"),
            {"action": "delete_selected", "_selected_action": ids, "post": "yes"},
        )
        assert response.status_code == 403
        assert Membership.objects.filter(pk__in=ids).count() == 2

    def test_owner_membership_of_inactive_company_can_be_deleted(self, admin_client, team, company):
        company.is_active = False
        company.save()
        url = reverse("admin:companies_membership_delete", args=[team["owner"].pk])
        assert admin_client.post(url, {"post": "yes"}).status_code == 302


class TestDealCardReadOnly:
    def test_is_read_only_on_the_change_page(self, admin_client, company):
        response = admin_client.get(change_url(company))
        assert "deal_card" in response.context["adminform"].readonly_fields
        assert 'name="deal_card"' not in response.content.decode()

    def test_post_cannot_change_it(self, admin_client, company):
        post_company(admin_client, company, [], initial=0, deal_card="{}")
        company.refresh_from_db()
        assert company.deal_card == default_deal_card()


class TestDealSidebarReadOnly:
    def test_is_read_only_on_the_change_page(self, admin_client, company):
        response = admin_client.get(change_url(company))
        assert "deal_sidebar" in response.context["adminform"].readonly_fields
        assert 'name="deal_sidebar"' not in response.content.decode()

    def test_post_cannot_change_it(self, admin_client, company):
        post_company(admin_client, company, [], initial=0, deal_sidebar="{}")
        company.refresh_from_db()
        assert company.deal_sidebar == default_deal_sidebar()


class TestMembershipLimits:
    @pytest.fixture
    def busy(self, make_user, make_membership):
        """Owns Globex."""
        user = make_user("busy@example.com")
        make_membership(user, Company.objects.create(name="Globex"), Role.OWNER)
        return user

    def test_company_inline_refuses_owner_of_another_company(
        self, admin_client, team, company, busy
    ):
        rows = [*team_rows(team), {"user": busy.pk, "company": company.pk, "role": Role.OWNER}]
        rows[0]["role"] = Role.ADMIN
        response = post_company(admin_client, company, rows, initial=len(rows) - 1)
        assert response.status_code == 200
        assert "already owns another company" in response.content.decode()

    def test_company_inline_refuses_member_of_another_company(
        self, admin_client, team, company, make_user, make_membership
    ):
        other_member = make_user("om@example.com")
        make_membership(other_member, Company.objects.create(name="Globex"), Role.MEMBER)
        rows = [
            *team_rows(team),
            {"user": other_member.pk, "company": company.pk, "role": Role.MEMBER},
        ]
        response = post_company(admin_client, company, rows, initial=len(rows) - 1)
        assert response.status_code == 200
        assert "belongs to another company" in response.content.decode()

    def test_company_inline_refuses_transfer_by_owner_member_of_another_company(
        self, admin_client, team, company, make_membership
    ):
        make_membership(team["owner"].user, Company.objects.create(name="Globex"), Role.MEMBER)
        rows = team_rows(
            team, {team["owner"].pk: {"role": Role.ADMIN}, team["member"].pk: {"role": Role.OWNER}}
        )
        response = post_company(admin_client, company, rows, initial=len(rows))
        assert response.status_code == 200
        assert "belongs to another company" in response.content.decode()
        team["owner"].refresh_from_db()
        assert team["owner"].role == Role.OWNER

    def test_company_inline_allows_owner_of_another_as_member(
        self, admin_client, team, company, busy
    ):
        rows = [*team_rows(team), {"user": busy.pk, "company": company.pk, "role": Role.MEMBER}]
        response = post_company(admin_client, company, rows, initial=len(rows) - 1)
        assert response.status_code == 302

    def test_add_page_refuses_owner_who_owns_another_company(self, admin_client, busy):
        data = {
            "name": "Initech",
            "is_active": "on",
            **inline_data("memberships", [{"user": busy.pk, "role": Role.OWNER}], 0),
        }
        response = admin_client.post(reverse("admin:companies_company_add"), data)
        assert response.status_code == 200
        assert "already owns another company" in response.content.decode()
        assert not Company.objects.filter(name="Initech").exists()

    def test_membership_admin_enforces_the_limits(self, admin_client, team, company, busy):
        # Owning Globex doesn't stop busy from joining Acme as admin...
        add = reverse("admin:companies_membership_add")
        allowed = admin_client.post(
            add, {"user": busy.pk, "company": company.pk, "role": Role.ADMIN}
        )
        assert allowed.status_code == 302
        # ...but a member of Acme can't also join Globex.
        globex = Company.objects.get(name="Globex")
        response = admin_client.post(
            add, {"user": team["member"].user_id, "company": globex.pk, "role": Role.MEMBER}
        )
        assert response.status_code == 200
        assert "belongs to another company" in response.content.decode()
        assert Membership.objects.filter(user=team["member"].user).count() == 1

    def test_unchanged_legacy_rows_are_not_revalidated(self, admin_client, team, company, busy):
        legacy = Membership.objects.create(user=busy, company=company, role=Role.MEMBER)
        Membership.objects.create(
            user=busy, company=Company.objects.create(name="Third"), role=Role.MEMBER
        )
        response = admin_client.post(
            reverse("admin:companies_membership_change", args=[legacy.pk]),
            {"user": busy.pk, "company": company.pk, "role": Role.MEMBER},
        )
        assert response.status_code == 302

    def test_missing_field_reports_only_the_field_error(self, admin_client, team):
        response = admin_client.post(
            reverse("admin:companies_membership_add"),
            {"user": team["member"].user_id, "role": Role.MEMBER},
        )
        assert response.status_code == 200
        assert "belongs to another company" not in response.content.decode()
