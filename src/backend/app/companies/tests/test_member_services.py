import pytest

from app.common.exceptions import Conflict, NotAllowed, NotFound
from app.companies import services
from app.companies.models import Membership, Role

pytestmark = pytest.mark.django_db


class TestAddMember:
    @pytest.mark.parametrize(
        ("actor", "role"),
        [("owner", Role.ADMIN), ("owner", Role.MEMBER), ("admin", Role.MEMBER)],
    )
    def test_allowed(self, team, make_user, actor, role):
        newcomer = make_user("new@example.com")
        membership = services.add_member(actor=team[actor], email=newcomer.email, role=role)
        assert membership.role == role
        assert membership.company == team[actor].company

    @pytest.mark.parametrize(
        ("actor", "role"),
        [
            ("owner", Role.OWNER),
            ("admin", Role.ADMIN),
            ("admin", Role.OWNER),
            ("member", Role.MEMBER),
        ],
    )
    def test_forbidden(self, team, make_user, actor, role):
        newcomer = make_user("new@example.com")
        with pytest.raises(NotAllowed):
            services.add_member(actor=team[actor], email=newcomer.email, role=role)
        assert not Membership.objects.filter(user=newcomer).exists()

    def test_email_is_normalized(self, team, make_user):
        newcomer = make_user("new@example.com")
        member = services.add_member(
            actor=team["owner"], email=" NEW@Example.com ", role=Role.MEMBER
        )
        assert member.user == newcomer

    def test_unknown_email_is_not_found(self, team):
        with pytest.raises(NotFound):
            services.add_member(actor=team["owner"], email="ghost@example.com", role=Role.MEMBER)

    def test_inactive_user_is_not_found(self, team, make_user):
        make_user("off@example.com", is_active=False)
        with pytest.raises(NotFound):
            services.add_member(actor=team["owner"], email="off@example.com", role=Role.MEMBER)

    def test_existing_member_conflicts(self, team):
        with pytest.raises(Conflict):
            services.add_member(
                actor=team["owner"], email=team["member"].user.email, role=Role.MEMBER
            )


class TestChangeRole:
    @pytest.mark.parametrize(
        ("actor", "target", "role"),
        [
            ("owner", "admin", Role.MEMBER),
            ("owner", "member", Role.ADMIN),
            ("admin", "member", Role.MEMBER),
        ],
    )
    def test_allowed(self, team, actor, target, role):
        services.change_role(actor=team[actor], target=team[target], role=role)
        team[target].refresh_from_db()
        assert team[target].role == role

    @pytest.mark.parametrize(
        ("actor", "target", "role"),
        [
            ("admin", "owner", Role.MEMBER),  # admin can't demote the owner
            ("admin", "admin2", Role.MEMBER),  # nor a peer admin
            ("admin", "member", Role.ADMIN),  # nor grant admin
            ("owner", "admin", Role.OWNER),  # ownership only via transfer
            ("member", "member2", Role.MEMBER),
        ],
    )
    def test_forbidden(self, team, actor, target, role):
        before = team[target].role
        with pytest.raises(NotAllowed):
            services.change_role(actor=team[actor], target=team[target], role=role)
        team[target].refresh_from_db()
        assert team[target].role == before

    @pytest.mark.parametrize("actor", ["owner", "admin"])
    def test_cannot_change_own_role(self, team, actor):
        with pytest.raises(NotAllowed):
            services.change_role(actor=team[actor], target=team[actor], role=Role.MEMBER)


class TestRemoveMember:
    @pytest.mark.parametrize(
        ("actor", "target"),
        [("owner", "admin"), ("owner", "member"), ("admin", "member")],
    )
    def test_allowed(self, team, actor, target):
        services.remove_member(actor=team[actor], target=team[target])
        assert not Membership.objects.filter(pk=team[target].pk).exists()

    @pytest.mark.parametrize(
        ("actor", "target"),
        [
            ("admin", "owner"),
            ("admin", "admin2"),
            ("member", "member2"),
            ("member", "owner"),
            ("owner", "owner"),  # owner can't leave without transferring
        ],
    )
    def test_forbidden(self, team, actor, target):
        with pytest.raises(NotAllowed):
            services.remove_member(actor=team[actor], target=team[target])
        assert Membership.objects.filter(pk=team[target].pk).exists()

    @pytest.mark.parametrize("actor", ["admin", "member"])
    def test_anyone_but_owner_can_leave(self, team, actor):
        services.remove_member(actor=team[actor], target=team[actor])
        assert not Membership.objects.filter(pk=team[actor].pk).exists()


class TestTransferOwnership:
    @pytest.mark.parametrize("target", ["admin", "member"])
    def test_owner_transfers_and_becomes_admin(self, team, target):
        services.transfer_ownership(actor=team["owner"], target=team[target])
        team["owner"].refresh_from_db()
        team[target].refresh_from_db()
        assert team[target].role == Role.OWNER
        assert team["owner"].role == Role.ADMIN
        company = team["owner"].company
        assert company.memberships.filter(role=Role.OWNER).count() == 1

    @pytest.mark.parametrize("actor", ["admin", "member"])
    def test_only_owner_can_transfer(self, team, actor):
        with pytest.raises(NotAllowed):
            services.transfer_ownership(actor=team[actor], target=team["member2"])
        team["owner"].refresh_from_db()
        assert team["owner"].role == Role.OWNER

    def test_cannot_transfer_to_self(self, team):
        with pytest.raises(Conflict):
            services.transfer_ownership(actor=team["owner"], target=team["owner"])


class TestMembershipLimits:
    @pytest.fixture
    def other(self, make_user):
        """A second company with its own owner, plus a user to move around."""
        owner = make_user("owner2@example.com")
        return services.create_company(owner=owner, name="Globex")

    def test_create_company_refused_when_already_owner(self, team):
        with pytest.raises(Conflict, match="already own a company"):
            services.create_company(owner=team["owner"].user, name="Second")

    def test_create_company_allowed_as_member_of_another(self, team):
        assert services.create_company(owner=team["member"].user, name="Mine").is_owner

    def test_create_company_allowed_when_old_one_is_inactive(self, team):
        services.set_company_active(team["owner"].company, active=False)
        assert services.create_company(owner=team["owner"].user, name="New").is_owner

    def test_add_member_refused_when_belongs_to_another_company(self, team, other):
        with pytest.raises(Conflict, match="belongs to another company"):
            services.add_member(actor=other, email=team["member"].user.email, role=Role.MEMBER)
        assert not Membership.objects.filter(
            company=other.company, user=team["member"].user
        ).exists()

    def test_add_member_allowed_for_owner_of_own_company(self, team, other):
        added = services.add_member(actor=other, email=team["owner"].user.email, role=Role.ADMIN)
        assert added.role == Role.ADMIN

    def test_add_member_allowed_when_other_company_is_inactive(self, team, other):
        services.set_company_active(team["member"].company, active=False)
        services.add_member(actor=other, email=team["member"].user.email, role=Role.MEMBER)

    def test_add_member_allowed_after_leaving_the_other_company(self, team, other):
        services.remove_member(actor=team["member"], target=team["member"])
        services.add_member(actor=other, email=team["member"].user.email, role=Role.MEMBER)

    def test_transfer_refused_when_target_owns_another_company(self, team, other):
        services.add_member(actor=other, email=team["owner"].user.email, role=Role.ADMIN)
        with pytest.raises(Conflict, match="already owns another company"):
            services.transfer_ownership(
                actor=other,
                target=Membership.objects.get(company=other.company, user=team["owner"].user),
            )
        other.refresh_from_db()
        assert other.role == Role.OWNER

    def test_transfer_refused_when_owner_belongs_to_another_company(self, team, other):
        services.add_member(actor=other, email=team["owner"].user.email, role=Role.MEMBER)
        with pytest.raises(Conflict, match="Leave it before transferring ownership"):
            services.transfer_ownership(actor=team["owner"], target=team["admin"])
        team["owner"].refresh_from_db()
        team["admin"].refresh_from_db()
        assert (team["owner"].role, team["admin"].role) == (Role.OWNER, Role.ADMIN)

    def test_transfer_allowed_when_owner_other_company_is_inactive(self, team, other):
        services.add_member(actor=other, email=team["owner"].user.email, role=Role.MEMBER)
        services.set_company_active(other.company, active=False)
        assert services.transfer_ownership(actor=team["owner"], target=team["admin"]).is_owner

    def test_transfer_allowed_when_target_other_company_is_inactive(self, team, other):
        added = services.add_member(actor=other, email=team["owner"].user.email, role=Role.ADMIN)
        services.set_company_active(team["owner"].company, active=False)
        assert services.transfer_ownership(actor=other, target=added).is_owner
