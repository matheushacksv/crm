import pytest

from app.companies.models import Company, Membership, Role

pytestmark = pytest.mark.django_db


def members_url(company) -> str:
    return f"/api/companies/{company.pk}/members"


def member_url(company, membership) -> str:
    return f"{members_url(company)}/{membership.user_id}"


def transfer_url(company) -> str:
    return f"/api/companies/{company.pk}/transfer-ownership"


@pytest.fixture
def as_(team, make_api_client):
    """`as_("admin")` -> API client authenticated as that team member."""
    return lambda key: make_api_client(team[key].user)


class TestListMembers:
    def test_any_member_can_list(self, as_, company):
        response = as_("member").get(members_url(company))
        assert response.status_code == 200
        body = response.json()["results"]
        assert [m["email"] for m in body] == sorted(m["email"] for m in body)
        assert {m["role"] for m in body} == {"owner", "admin", "member"}
        assert set(body[0]) == {"user_id", "email", "name", "role", "joined_at"}

    def test_non_member_gets_404(self, team, company, make_user, make_api_client):
        stranger = make_api_client(make_user("stranger@example.com"))
        assert stranger.get(members_url(company)).status_code == 404

    def test_does_not_leak_other_tenants(self, as_, company, make_user, make_membership):
        other = Company.objects.create(name="Globex")
        make_membership(make_user("other@example.com"), other)
        emails = [m["email"] for m in as_("owner").get(members_url(company)).json()["results"]]
        assert "other@example.com" not in emails


class TestAddMember:
    def test_admin_adds_member(self, as_, company, make_user):
        make_user("new@example.com")
        response = as_("admin").post(
            members_url(company),
            {"email": "  NEW@example.com "},
            content_type="application/json",
        )
        assert response.status_code == 201
        assert response.json()["role"] == "member"

    def test_admin_cannot_add_admin(self, as_, company, make_user):
        make_user("new@example.com")
        response = as_("admin").post(
            members_url(company),
            {"email": "new@example.com", "role": "admin"},
            content_type="application/json",
        )
        assert response.status_code == 403
        assert "detail" in response.json()

    def test_member_cannot_add(self, as_, company, make_user):
        make_user("new@example.com")
        response = as_("member").post(
            members_url(company), {"email": "new@example.com"}, content_type="application/json"
        )
        assert response.status_code == 403

    def test_unknown_user_gets_404(self, as_, company):
        response = as_("owner").post(
            members_url(company), {"email": "ghost@example.com"}, content_type="application/json"
        )
        assert response.status_code == 404

    def test_existing_member_gets_409(self, as_, company):
        response = as_("owner").post(
            members_url(company), {"email": "member@example.com"}, content_type="application/json"
        )
        assert response.status_code == 409

    def test_invalid_role_gets_422(self, as_, company):
        response = as_("owner").post(
            members_url(company),
            {"email": "x@example.com", "role": "god"},
            content_type="application/json",
        )
        assert response.status_code == 422


class TestChangeRole:
    def test_owner_promotes_member(self, as_, team, company):
        response = as_("owner").patch(
            member_url(company, team["member"]), {"role": "admin"}, content_type="application/json"
        )
        assert response.status_code == 200
        assert response.json()["role"] == "admin"

    def test_admin_cannot_demote_owner(self, as_, team, company):
        response = as_("admin").patch(
            member_url(company, team["owner"]), {"role": "member"}, content_type="application/json"
        )
        assert response.status_code == 403
        team["owner"].refresh_from_db()
        assert team["owner"].role == Role.OWNER

    def test_cannot_promote_to_owner(self, as_, team, company):
        response = as_("owner").patch(
            member_url(company, team["admin"]), {"role": "owner"}, content_type="application/json"
        )
        assert response.status_code == 403

    def test_unknown_member_gets_404(self, as_, company, make_user):
        outsider = make_user("out@example.com")
        response = as_("owner").patch(
            f"{members_url(company)}/{outsider.pk}",
            {"role": "member"},
            content_type="application/json",
        )
        assert response.status_code == 404


class TestRemoveMember:
    def test_admin_cannot_remove_owner(self, as_, team, company):
        response = as_("admin").delete(member_url(company, team["owner"]))
        assert response.status_code == 403
        assert Membership.objects.filter(pk=team["owner"].pk).exists()

    def test_admin_cannot_remove_other_admin(self, as_, team, company):
        response = as_("admin").delete(member_url(company, team["admin2"]))
        assert response.status_code == 403

    def test_owner_removes_admin(self, as_, team, company):
        response = as_("owner").delete(member_url(company, team["admin"]))
        assert response.status_code == 204
        assert not Membership.objects.filter(pk=team["admin"].pk).exists()

    def test_member_can_leave(self, as_, team, company):
        response = as_("member").delete(member_url(company, team["member"]))
        assert response.status_code == 204
        assert as_("member").get(members_url(company)).status_code == 404

    def test_owner_cannot_leave(self, as_, team, company):
        response = as_("owner").delete(member_url(company, team["owner"]))
        assert response.status_code == 403


class TestTransferOwnership:
    def test_owner_transfers(self, as_, team, company):
        response = as_("owner").post(
            transfer_url(company),
            {"user_id": team["admin"].user_id},
            content_type="application/json",
        )
        assert response.status_code == 200
        assert response.json()["role"] == "owner"
        team["owner"].refresh_from_db()
        assert team["owner"].role == Role.ADMIN
        # New owner can now delete the company; old owner no longer can.
        assert as_("owner").delete(f"/api/companies/{company.pk}").status_code == 403

    def test_admin_cannot_transfer(self, as_, team, company):
        response = as_("admin").post(
            transfer_url(company),
            {"user_id": team["admin"].user_id},
            content_type="application/json",
        )
        assert response.status_code == 403

    def test_transfer_to_self_gets_409(self, as_, team, company):
        response = as_("owner").post(
            transfer_url(company),
            {"user_id": team["owner"].user_id},
            content_type="application/json",
        )
        assert response.status_code == 409

    def test_transfer_to_non_member_gets_404(self, as_, company, make_user):
        outsider = make_user("out@example.com")
        response = as_("owner").post(
            transfer_url(company), {"user_id": outsider.pk}, content_type="application/json"
        )
        assert response.status_code == 404


class TestListMembersFiltersAndOrdering:
    def emails(self, response):
        assert response.status_code == 200
        return [m["email"] for m in response.json()["results"]]

    def test_default_ordering_is_email(self, as_, company):
        emails = self.emails(as_("member").get(members_url(company)))
        assert emails == sorted(emails)

    def test_filter_by_role(self, as_, company):
        emails = self.emails(as_("member").get(members_url(company), {"role": "admin"}))
        assert emails == ["admin2@example.com", "admin@example.com"]

    def test_invalid_role_filter_is_422(self, as_, company):
        response = as_("member").get(members_url(company), {"role": "god"})
        assert response.status_code == 422

    def test_order_by_role_then_email(self, as_, company):
        response = as_("member").get(members_url(company), {"ordering": "role,email"})
        roles = [m["role"] for m in response.json()["results"]]
        assert roles == sorted(roles)

    def test_search_by_email(self, as_, company):
        assert self.emails(as_("member").get(members_url(company), {"search": "owner@"})) == [
            "owner@example.com"
        ]

    def test_search_by_name(self, as_, team, company):
        user = team["member2"].user
        user.name = "Zélia Souza"
        user.save()
        emails = self.emails(as_("member").get(members_url(company), {"search": "souza"}))
        assert emails == ["member2@example.com"]

    def test_filter_and_search_combine(self, as_, company):
        response = as_("member").get(members_url(company), {"role": "member", "search": "2"})
        assert self.emails(response) == ["member2@example.com"]

    def test_order_by_name_puts_nulls_last(self, as_, team, company):
        user = team["member2"].user
        user.name = "ana"
        user.save()
        names = [
            m["name"]
            for m in as_("member").get(members_url(company), {"ordering": "name"}).json()["results"]
        ]
        assert names[0] == "ana"
        assert names[1:] == [None] * 4


class TestMembershipLimits:
    def test_add_member_of_another_company_gets_409(self, as_, make_user, make_membership):
        busy = make_user("busy@example.com")
        make_membership(busy, Company.objects.create(name="Globex"), Role.MEMBER)
        response = as_("owner").post(
            members_url(Membership.objects.get(user__email="owner@example.com").company),
            {"email": busy.email},
            content_type="application/json",
        )
        assert response.status_code == 409
        assert response.json() == {"detail": "This user already belongs to another company."}

    def test_transfer_to_owner_of_another_company_gets_409(
        self, as_, team, company, make_user, make_membership
    ):
        busy = make_user("busy@example.com")
        make_membership(busy, Company.objects.create(name="Globex"), Role.OWNER)
        make_membership(busy, company, Role.ADMIN)
        response = as_("owner").post(
            transfer_url(company), {"user_id": busy.pk}, content_type="application/json"
        )
        assert response.status_code == 409
        assert response.json() == {"detail": "This user already owns another company."}

    def test_owner_member_of_another_company_cannot_transfer(
        self, as_, team, company, make_membership
    ):
        make_membership(team["owner"].user, Company.objects.create(name="Globex"), Role.MEMBER)
        response = as_("owner").post(
            transfer_url(company),
            {"user_id": team["admin"].user_id},
            content_type="application/json",
        )
        assert response.status_code == 409
        assert response.json() == {
            "detail": "You already belong to another company. "
            "Leave it before transferring ownership."
        }
