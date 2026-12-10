from unittest import mock

import pytest
from django.db import IntegrityError
from ninja_jwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from ninja_jwt.tokens import RefreshToken

from app.accounts import services
from app.accounts.models import User
from app.common.exceptions import Conflict, InvalidData
from app.companies.models import Company, Role

pytestmark = pytest.mark.django_db

STRONG = "Outr@-Senha-F0rte"


class TestRegisterUser:
    def test_creates_user(self):
        user = services.register_user(email=" Ana@Example.com ", password=STRONG, name=" Ana ")
        assert user.pk is not None
        assert user.email == "ana@example.com"
        assert user.name == "Ana"
        assert user.check_password(STRONG)

    @pytest.mark.parametrize("name", [None, "", "   "])
    def test_blank_name_is_stored_as_none(self, name):
        user = services.register_user(email="a@example.com", password=STRONG, name=name)
        assert user.name is None

    @pytest.mark.parametrize("email", ["", "   ", "not-an-email", "a@", "@b.com"])
    def test_rejects_invalid_email(self, email):
        with pytest.raises(InvalidData):
            services.register_user(email=email, password=STRONG)
        assert not User.objects.exists()

    @pytest.mark.parametrize(
        "password",
        ["short", "12345678901", "password123", "ana@example.com"],
        ids=["too-short", "numeric", "common", "similar-to-email"],
    )
    def test_rejects_weak_password(self, password):
        with pytest.raises(InvalidData) as exc:
            services.register_user(email="ana@example.com", password=password)
        assert isinstance(exc.value.detail, list)
        assert exc.value.detail
        assert not User.objects.exists()

    def test_duplicate_email_conflicts(self, user):
        with pytest.raises(Conflict):
            services.register_user(email=user.email.upper(), password=STRONG)

    def test_race_on_duplicate_email_conflicts(self):
        with (
            mock.patch.object(User.objects, "create_user", side_effect=IntegrityError),
            pytest.raises(Conflict),
        ):
            services.register_user(email="a@example.com", password=STRONG)


class TestUpdateProfile:
    def test_updates_name(self, user):
        services.update_profile(user, name="  Ana Maria ")
        user.refresh_from_db()
        assert user.name == "Ana Maria"

    def test_clears_name(self, user):
        services.update_profile(user, name="Ana")
        services.update_profile(user, name=None)
        user.refresh_from_db()
        assert user.name is None


class TestChangePassword:
    def test_changes_password(self, user, password):
        services.change_password(user, current_password=password, new_password=STRONG)
        user.refresh_from_db()
        assert user.check_password(STRONG)

    def test_wrong_current_password(self, user, password):
        with pytest.raises(InvalidData):
            services.change_password(user, current_password="wrong", new_password=STRONG)
        user.refresh_from_db()
        assert user.check_password(password)

    def test_same_password(self, user, password):
        with pytest.raises(InvalidData):
            services.change_password(user, current_password=password, new_password=password)

    def test_weak_new_password(self, user, password):
        with pytest.raises(InvalidData):
            services.change_password(user, current_password=password, new_password="123")
        user.refresh_from_db()
        assert user.check_password(password)


class TestDeactivateUser:
    def test_deactivates(self, user):
        services.deactivate_user(user)
        user.refresh_from_db()
        assert user.is_active is False
        assert user.deactivated_at is not None
        assert User.objects.filter(pk=user.pk).exists()

    def test_owner_of_active_company_cannot_deactivate(self, user, company, make_membership):
        make_membership(user, company, Role.OWNER)
        with pytest.raises(Conflict):
            services.deactivate_user(user)
        user.refresh_from_db()
        assert user.is_active is True

    @pytest.mark.parametrize("role", [Role.ADMIN, Role.MEMBER])
    def test_non_owner_member_can_deactivate(self, user, company, make_membership, role):
        make_membership(user, company, role)
        services.deactivate_user(user)
        user.refresh_from_db()
        assert user.is_active is False

    def test_owner_of_deleted_company_can_deactivate(self, user, make_membership):
        old = Company.objects.create(name="Old", is_active=False)
        make_membership(user, old, Role.OWNER)
        services.deactivate_user(user)
        user.refresh_from_db()
        assert user.is_active is False


def _live_tokens(user):
    return OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True)


class TestRevokeRefreshTokens:
    def test_blacklists_all_tokens_of_user_only(self, user, make_user):
        other = make_user(email="other@example.com")
        for u in (user, user, other):
            RefreshToken.for_user(u)
        services.revoke_refresh_tokens(user)
        assert not _live_tokens(user).exists()
        assert OutstandingToken.objects.filter(user=user).count() == 2
        assert _live_tokens(other).count() == 1

    def test_is_idempotent(self, user):
        RefreshToken.for_user(user).blacklist()
        RefreshToken.for_user(user)
        services.revoke_refresh_tokens(user)
        services.revoke_refresh_tokens(user)
        assert BlacklistedToken.objects.filter(token__user=user).count() == 2

    def test_change_password_revokes(self, user, password):
        RefreshToken.for_user(user)
        services.change_password(user, current_password=password, new_password=STRONG)
        assert not _live_tokens(user).exists()

    def test_failed_change_password_keeps_tokens(self, user):
        RefreshToken.for_user(user)
        with pytest.raises(InvalidData):
            services.change_password(user, current_password="wrong", new_password=STRONG)
        assert _live_tokens(user).count() == 1

    def test_deactivate_revokes(self, user):
        RefreshToken.for_user(user)
        services.deactivate_user(user)
        assert not _live_tokens(user).exists()
