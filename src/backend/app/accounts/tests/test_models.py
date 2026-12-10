import pytest
from django.db import IntegrityError

from app.accounts.models import User

pytestmark = pytest.mark.django_db


class TestUserManager:
    def test_create_user_normalizes_email(self):
        user = User.objects.create_user(email="  John@Example.COM ", password="x")
        assert user.email == "john@example.com"

    def test_create_user_hashes_password(self):
        user = User.objects.create_user(email="a@example.com", password="secret")
        assert user.password != "secret"
        assert user.check_password("secret")

    def test_create_user_defaults(self):
        user = User.objects.create_user(email="a@example.com", password="x")
        assert user.is_active is True
        assert user.is_staff is False
        assert user.is_superuser is False
        assert user.joined_at is not None
        assert user.deactivated_at is None

    def test_create_user_without_password_is_unusable(self):
        user = User.objects.create_user(email="a@example.com")
        assert user.has_usable_password() is False

    @pytest.mark.parametrize("email", ["", None])
    def test_create_user_requires_email(self, email):
        with pytest.raises(ValueError, match="E-mail is required"):
            User.objects.create_user(email=email, password="x")

    def test_email_is_unique(self):
        User.objects.create_user(email="a@example.com", password="x")
        with pytest.raises(IntegrityError):
            User.objects.create_user(email="A@example.com", password="x")

    def test_create_superuser(self):
        user = User.objects.create_superuser(email="root@example.com", password="x")
        assert user.is_superuser is True
        assert user.is_staff is True


def test_str_returns_email(user):
    assert str(user) == "user@example.com"
