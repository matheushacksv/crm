import pytest
from django.contrib import admin
from django.urls import reverse

from app.accounts.admin import UserAdmin
from app.accounts.models import User
from app.common.tests.admin_helpers import inline_data, membership_rows
from app.companies.models import Company, Membership, Role

pytestmark = pytest.mark.django_db

CHANGELIST = "admin:accounts_user_changelist"


def change_url(user):
    return reverse("admin:accounts_user_change", args=[user.pk])


def post_user(admin_client, user, *, rows=None, **overrides):
    memberships = list(user.memberships.order_by("pk"))
    if rows is None:
        rows = membership_rows(memberships, parent="user", other="company")
    data = {
        "email": user.email,
        "name": user.name or "",
        "is_active": user.is_active,
        "is_staff": user.is_staff,
        "is_superuser": user.is_superuser,
        **overrides,
    }
    data = {k: ("on" if v is True else v) for k, v in data.items() if v is not False}
    data.update(inline_data("memberships", rows, initial=len(memberships)))
    return admin_client.post(change_url(user), data)


def test_user_admin_is_registered():
    assert isinstance(admin.site._registry[User], UserAdmin)


class TestChangelist:
    def test_shows_companies_count(self, admin_client, team):
        response = admin_client.get(reverse(CHANGELIST), {"q": "owner@"})
        assert response.status_code == 200
        assert response.context["cl"].result_list[0]._companies_count == 1

    def test_search_by_name(self, admin_client, make_user):
        make_user("ana@example.com", name="Ana Maria")
        make_user("bob@example.com")
        response = admin_client.get(reverse(CHANGELIST), {"q": "maria"})
        assert [u.email for u in response.context["cl"].result_list] == ["ana@example.com"]


class TestAddAndChange:
    def test_add_user_with_name(self, admin_client):
        response = admin_client.post(
            reverse("admin:accounts_user_add"),
            {
                "email": "new@example.com",
                "name": "Novo",
                "usable_password": "true",
                "password1": "S3nh@-F0rte-123",
                "password2": "S3nh@-F0rte-123",
            },
        )
        assert response.status_code == 302
        user = User.objects.get(email="new@example.com")
        assert user.name == "Novo"
        assert user.check_password("S3nh@-F0rte-123")

    def test_add_page_has_no_inline(self, admin_client):
        response = admin_client.get(reverse("admin:accounts_user_add"))
        assert response.context["inline_admin_formsets"] == []

    def test_change_page_has_memberships_inline(self, admin_client, team):
        response = admin_client.get(change_url(team["owner"].user))
        assert response.status_code == 200
        assert len(response.context["inline_admin_formsets"]) == 1
        assert "Acme" in response.content.decode()

    def test_update_name(self, admin_client, user):
        assert post_user(admin_client, user, name="Ana").status_code == 302
        user.refresh_from_db()
        assert user.name == "Ana"


class TestActivation:
    def test_unchecking_active_sets_deactivated_at(self, admin_client, user):
        assert post_user(admin_client, user, is_active=False).status_code == 302
        user.refresh_from_db()
        assert user.is_active is False
        assert user.deactivated_at is not None

    def test_rechecking_active_clears_deactivated_at(self, admin_client, user):
        post_user(admin_client, user, is_active=False)
        user.refresh_from_db()
        assert post_user(admin_client, user, is_active=True).status_code == 302
        user.refresh_from_db()
        assert user.is_active is True
        assert user.deactivated_at is None

    def test_owner_cannot_be_deactivated_by_form(self, admin_client, team):
        owner = team["owner"].user
        response = post_user(admin_client, owner, is_active=False)
        assert response.status_code == 200
        assert "Transfer ownership" in response.content.decode()
        owner.refresh_from_db()
        assert owner.is_active is True

    def test_deactivate_action_skips_owners(self, admin_client, team):
        ids = [team["owner"].user_id, team["member"].user_id]
        response = admin_client.post(
            reverse(CHANGELIST),
            {"action": "deactivate_users", "_selected_action": ids},
            follow=True,
        )
        content = response.content.decode()
        assert "1 user(s) deactivated" in content
        assert "owner@example.com" in content
        assert User.objects.get(pk=team["owner"].user_id).is_active is True
        member = User.objects.get(pk=team["member"].user_id)
        assert member.is_active is False
        assert member.deactivated_at is not None

    def test_reactivate_action(self, admin_client, make_user):
        off = make_user("off@example.com", is_active=False)
        admin_client.post(
            reverse(CHANGELIST), {"action": "reactivate_users", "_selected_action": [off.pk]}
        )
        off.refresh_from_db()
        assert off.is_active is True


class TestDelete:
    def test_owner_cannot_be_deleted(self, admin_client, team):
        url = reverse("admin:accounts_user_delete", args=[team["owner"].user_id])
        assert admin_client.get(url).status_code == 403

    def test_owner_of_inactive_company_can_be_deleted(self, admin_client, user, make_membership):
        make_membership(user, Company.objects.create(name="Old", is_active=False), Role.OWNER)
        url = reverse("admin:accounts_user_delete", args=[user.pk])
        assert admin_client.post(url, {"post": "yes"}).status_code == 302
        assert not User.objects.filter(pk=user.pk).exists()

    def test_bulk_delete_with_an_owner_is_refused(self, admin_client, team):
        ids = [team["owner"].user_id, team["member"].user_id]
        response = admin_client.post(
            reverse(CHANGELIST),
            {"action": "delete_selected", "_selected_action": ids, "post": "yes"},
        )
        assert response.status_code == 403
        assert User.objects.filter(pk__in=ids).count() == 2

    def test_bulk_delete_of_non_owners(self, admin_client, team):
        ids = [team["member"].user_id, team["member2"].user_id]
        admin_client.post(
            reverse(CHANGELIST),
            {"action": "delete_selected", "_selected_action": ids, "post": "yes"},
        )
        assert not User.objects.filter(pk__in=ids).exists()


class TestUserMembershipsInline:
    def test_demoting_owner_is_blocked(self, admin_client, team):
        owner = team["owner"]
        rows = membership_rows(
            [owner], parent="user", other="company", changes={owner.pk: {"role": Role.ADMIN}}
        )
        response = post_user(admin_client, owner.user, rows=rows)
        assert response.status_code == 200
        assert "transferring ownership" in response.content.decode()
        owner.refresh_from_db()
        assert owner.role == Role.OWNER

    def test_deleting_owner_membership_is_blocked(self, admin_client, team):
        owner = team["owner"]
        rows = membership_rows(
            [owner], parent="user", other="company", changes={owner.pk: {"DELETE": True}}
        )
        response = post_user(admin_client, owner.user, rows=rows)
        assert response.status_code == 200
        assert Membership.objects.filter(pk=owner.pk).exists()

    def test_adding_second_owner_is_a_form_error(self, admin_client, team, company, make_user):
        newcomer = make_user("new@example.com")
        rows = [{"user": newcomer.pk, "company": company.pk, "role": Role.OWNER}]
        response = post_user(admin_client, newcomer, rows=rows)
        assert response.status_code == 200
        assert "already has an owner" in response.content.decode()

    def test_join_company_as_member(self, admin_client, team, company, make_user):
        newcomer = make_user("new@example.com")
        rows = [{"user": newcomer.pk, "company": company.pk, "role": Role.MEMBER}]
        assert post_user(admin_client, newcomer, rows=rows).status_code == 302
        assert company.memberships.filter(user=newcomer, role=Role.MEMBER).exists()

    def test_member_can_change_role_and_leave(self, admin_client, team):
        member = team["member"]
        rows = membership_rows(
            [member], parent="user", other="company", changes={member.pk: {"DELETE": True}}
        )
        assert post_user(admin_client, member.user, rows=rows).status_code == 302
        assert not Membership.objects.filter(pk=member.pk).exists()


class TestUserMembershipsLimits:
    def test_joining_a_second_company_is_a_form_error(
        self, admin_client, team, make_user, make_membership
    ):
        globex = Company.objects.create(name="Globex")
        newcomer = make_user("new@example.com")
        make_membership(newcomer, globex, Role.MEMBER)
        rows = [
            *membership_rows(list(newcomer.memberships.all()), parent="user", other="company"),
            {"company": team["owner"].company_id, "role": Role.MEMBER},
        ]
        response = post_user(admin_client, newcomer, rows=rows)
        assert response.status_code == 200
        assert "belongs to another company" in response.content.decode()
