import time

import pytest
from ninja_jwt.tokens import AccessToken

pytestmark = pytest.mark.django_db

PAIR_URL = "/api/token/pair"
VERIFY_URL = "/api/token/verify"


def test_obtain_token_pair(client, user, password):
    response = client.post(
        PAIR_URL,
        {"email": user.email, "password": password},
        content_type="application/json",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == user.email
    assert body["access"]
    assert body["refresh"]


def test_obtain_token_pair_with_wrong_password(client, user):
    response = client.post(
        PAIR_URL,
        {"email": user.email, "password": "wrong"},
        content_type="application/json",
    )
    assert response.status_code == 401


def test_inactive_user_cannot_obtain_token(client, user, password):
    user.is_active = False
    user.save()
    response = client.post(
        PAIR_URL,
        {"email": user.email, "password": password},
        content_type="application/json",
    )
    assert response.status_code == 401


def test_verify_issued_token(client, user, password):
    access = client.post(
        PAIR_URL,
        {"email": user.email, "password": password},
        content_type="application/json",
    ).json()["access"]
    response = client.post(VERIFY_URL, {"token": access}, content_type="application/json")
    assert response.status_code == 200


REFRESH_URL = "/api/token/refresh"
BLACKLIST_URL = "/api/token/blacklist"


def _post(client, url, data):
    return client.post(url, data, content_type="application/json")


def _pair(client, user, password):
    return _post(client, PAIR_URL, {"email": user.email, "password": password}).json()


def test_refresh_rotates_and_rejects_old_refresh(client, user, password):
    old = _pair(client, user, password)["refresh"]
    response = _post(client, REFRESH_URL, {"refresh": old})
    assert response.status_code == 200
    body = response.json()
    assert body["access"]
    assert body["refresh"] != old
    assert _post(client, REFRESH_URL, {"refresh": old}).status_code == 401
    assert _post(client, REFRESH_URL, {"refresh": body["refresh"]}).status_code == 200


def test_blacklisted_refresh_cannot_refresh(client, user, password):
    refresh = _pair(client, user, password)["refresh"]
    assert _post(client, BLACKLIST_URL, {"refresh": refresh}).status_code == 200
    assert _post(client, REFRESH_URL, {"refresh": refresh}).status_code == 401


def test_password_change_revokes_refresh(client, user, password):
    tokens = _pair(client, user, password)
    response = client.post(
        "/api/users/me/change-password",
        {"current_password": password, "new_password": "N3w-str0ng-pass!"},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {tokens['access']}",
    )
    assert response.status_code == 204
    assert _post(client, REFRESH_URL, {"refresh": tokens["refresh"]}).status_code == 401


def test_access_token_expires_in_about_15_minutes(client, user, password):
    access = _pair(client, user, password)["access"]
    claims = AccessToken(access)
    remaining = claims["exp"] - time.time()
    assert 14 * 60 < remaining <= 15 * 60
