import uuid
from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import timezone

from app.companies.models import Company, Membership, Role, default_deal_card, default_deal_sidebar

pytestmark = pytest.mark.django_db


class TestDealCardDefault:
    def test_defaults_are_independent_dicts(self, company):
        default_deal_card()["card"].append("value")
        assert default_deal_card()["card"] == ["tags", "contact", "owner"]
        assert company.deal_card == default_deal_card()
        assert company.deal_card is not Company().deal_card


class TestDealSidebarDefault:
    def test_defaults_are_independent_dicts(self, company):
        default_deal_sidebar()["sections"].append("deal")
        assert default_deal_sidebar() == {"sections": [], "fields": {}}
        assert company.deal_sidebar == default_deal_sidebar()
        assert company.deal_sidebar is not Company().deal_sidebar


class TestCompanyFields:
    def test_create_company(self, company):
        assert isinstance(company.pk, uuid.UUID)
        assert company.name == "Acme"
        assert company.is_active is True

    def test_ids_are_unique_uuids(self):
        a = Company.objects.create(name="A")
        b = Company.objects.create(name="B")
        assert a.pk != b.pk

    def test_str_returns_name(self, company):
        assert str(company) == "Acme"

    def test_name_is_required(self):
        with pytest.raises(ValidationError) as exc:
            Company(name="").full_clean()
        assert "name" in exc.value.message_dict

    def test_name_accepts_max_length(self):
        Company(name="a" * 150).full_clean()

    def test_name_rejects_over_max_length(self):
        with pytest.raises(ValidationError) as exc:
            Company(name="a" * 151).full_clean()
        assert "name" in exc.value.message_dict


class TestCompanyTimestamps:
    def test_timestamps_are_set_on_create(self, company):
        assert company.created_at is not None
        assert company.updated_at is not None
        assert company.created_at <= timezone.now()

    def test_save_refreshes_updated_at_only(self, company):
        created_at = company.created_at
        backdated = company.updated_at - timedelta(minutes=5)
        Company.objects.filter(pk=company.pk).update(updated_at=backdated)
        company.refresh_from_db()

        company.name = "Acme Corp"
        company.save()
        company.refresh_from_db()

        assert company.created_at == created_at
        assert company.updated_at > backdated


class TestCompanyMeta:
    def test_default_ordering_by_name(self):
        for name in ("Zeta", "Alpha", "Mid"):
            Company.objects.create(name=name)
        assert list(Company.objects.values_list("name", flat=True)) == [
            "Alpha",
            "Mid",
            "Zeta",
        ]

    def test_verbose_names(self):
        assert Company._meta.verbose_name == "company"
        assert Company._meta.verbose_name_plural == "companies"

    def test_active_queryset_excludes_inactive(self, company):
        Company.objects.create(name="Old", is_active=False)
        assert list(Company.objects.active()) == [company]


class TestMembership:
    def test_default_role_is_member(self, user, company):
        membership = Membership.objects.create(user=user, company=company)
        assert membership.role == Role.MEMBER

    def test_str(self, user, company, make_membership):
        membership = make_membership(user, company, Role.ADMIN)
        assert str(membership) == "user@example.com @ Acme (admin)"

    def test_user_cannot_join_same_company_twice(self, user, company, make_membership):
        make_membership(user, company)
        with pytest.raises(IntegrityError):
            make_membership(user, company, Role.ADMIN)

    @pytest.mark.parametrize(
        ("role", "can_manage", "is_owner"),
        [
            (Role.OWNER, True, True),
            (Role.ADMIN, True, False),
            (Role.MEMBER, False, False),
        ],
    )
    def test_role_permissions(self, user, company, make_membership, role, can_manage, is_owner):
        membership = make_membership(user, company, role)
        assert membership.can_manage is can_manage
        assert membership.is_owner is is_owner

    def test_company_has_a_single_owner(self, make_user, company, make_membership):
        make_membership(make_user("a@example.com"), company, Role.OWNER)
        with pytest.raises(IntegrityError):
            make_membership(make_user("b@example.com"), company, Role.OWNER)

    def test_same_user_can_own_many_companies(self, user, company, make_membership):
        make_membership(user, company, Role.OWNER)
        make_membership(user, Company.objects.create(name="Globex"), Role.OWNER)
        assert user.memberships.filter(role=Role.OWNER).count() == 2

    @pytest.mark.parametrize(
        ("actor", "target", "expected"),
        [
            ("owner", "admin", True),
            ("owner", "member", True),
            ("admin", "member", True),
            ("admin", "admin2", False),
            ("admin", "owner", False),
            ("member", "member2", False),
            ("member", "admin", False),
        ],
    )
    def test_outranks(self, team, actor, target, expected):
        assert team[actor].outranks(team[target]) is expected

    @pytest.mark.parametrize(
        ("actor", "role", "expected"),
        [
            ("owner", Role.ADMIN, True),
            ("owner", Role.MEMBER, True),
            ("owner", Role.OWNER, False),
            ("admin", Role.MEMBER, True),
            ("admin", Role.ADMIN, False),
            ("admin", Role.OWNER, False),
            ("member", Role.MEMBER, False),
        ],
    )
    def test_can_assign(self, team, actor, role, expected):
        assert team[actor].can_assign(role) is expected

    def test_role_is_scoped_per_company(self, user, company, make_membership):
        other = Company.objects.create(name="Globex")
        make_membership(user, company, Role.OWNER)
        make_membership(user, other, Role.MEMBER)
        roles = dict(user.memberships.values_list("company__name", "role"))
        assert roles == {"Acme": Role.OWNER, "Globex": Role.MEMBER}

    def test_active_excludes_inactive_company(self, user, company, make_membership):
        make_membership(user, company)
        make_membership(user, Company.objects.create(name="Old", is_active=False))
        assert [m.company for m in Membership.objects.active()] == [company]

    def test_active_excludes_inactive_user(self, make_user, company, make_membership):
        make_membership(make_user("on@example.com"), company)
        make_membership(make_user("off@example.com", is_active=False), company)
        emails = [m.user.email for m in Membership.objects.active()]
        assert emails == ["on@example.com"]


class TestCompanyMembers:
    def test_company_starts_without_members(self, company):
        assert company.members.count() == 0

    def test_company_has_many_members(self, make_user, company, make_membership):
        alice = make_user("alice@example.com")
        bob = make_user("bob@example.com")
        make_membership(alice, company)
        make_membership(bob, company)
        assert set(company.members.all()) == {alice, bob}

    def test_user_can_belong_to_many_companies(self, user, company, make_membership):
        other = Company.objects.create(name="Globex")
        make_membership(user, company)
        make_membership(user, other)
        assert set(user.companies.all()) == {company, other}

    def test_deleting_company_keeps_users(self, user, company, make_membership):
        make_membership(user, company)
        company.delete()
        assert not user.companies.exists()
        assert not Membership.objects.exists()

    def test_deleting_user_keeps_company(self, user, company, make_membership):
        make_membership(user, company)
        user.delete()
        assert Company.objects.filter(pk=company.pk).exists()
        assert not company.members.exists()
