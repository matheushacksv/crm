from collections.abc import Callable

import pytest
from django.core.cache import cache
from django.test import Client
from ninja_jwt.tokens import AccessToken

from app.accounts.models import User
from app.companies.models import Company, Membership, Role

DEFAULT_PASSWORD = "S3nh@-F0rte-123"


@pytest.fixture(autouse=True)
def _plain_static_storage(settings):
    """Manifest storage needs `collectstatic`; tests don't run it."""
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture(autouse=True)
def _no_ssl_redirect(settings):
    """The test client speaks plain HTTP; CI runs with DEBUG=False (redirect on by default)."""
    settings.SECURE_SSL_REDIRECT = False


@pytest.fixture(autouse=True)
def _fast_password_hasher(settings):
    """PBKDF2 is slow by design; tests create many users."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def password() -> str:
    return DEFAULT_PASSWORD


@pytest.fixture
def make_user(db, password) -> Callable[..., User]:
    def _make_user(email: str = "user@example.com", **extra) -> User:
        return User.objects.create_user(email=email, password=password, **extra)

    return _make_user


@pytest.fixture
def user(make_user) -> User:
    return make_user()


@pytest.fixture
def make_api_client() -> Callable[[User], Client]:
    def _make_api_client(user: User) -> Client:
        token = str(AccessToken.for_user(user))
        return Client(headers={"Authorization": f"Bearer {token}"})

    return _make_api_client


@pytest.fixture
def api_client(make_api_client, user) -> Client:
    return make_api_client(user)


@pytest.fixture
def company(db) -> Company:
    return Company.objects.create(name="Acme")


@pytest.fixture
def make_membership(db):
    def _make_membership(user, company, role=Role.MEMBER) -> Membership:
        return Membership.objects.create(user=user, company=company, role=role)

    return _make_membership


@pytest.fixture
def team(make_user, company, make_membership) -> dict[str, Membership]:
    """A company with one owner, two admins and two members."""
    roles = {
        "owner": Role.OWNER,
        "admin": Role.ADMIN,
        "admin2": Role.ADMIN,
        "member": Role.MEMBER,
        "member2": Role.MEMBER,
    }
    return {
        key: make_membership(make_user(f"{key}@example.com"), company, role)
        for key, role in roles.items()
    }


@pytest.fixture
def admin_user(db) -> User:
    """Overrides pytest-django's (admin@example.com clashes with `team`)."""
    return User.objects.create_superuser(email="superuser@example.com", password="x")


@pytest.fixture(autouse=True)
def _no_redis(settings):
    """Tests never touch Redis, even if a developer's .env sets REDIS_URL: in-memory
    channel layer, and a per-process cache cleared before each test (throttle counters)."""
    settings.CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
    settings.CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "tests"}
    }
    cache.clear()  # throttle counters must not leak between tests
