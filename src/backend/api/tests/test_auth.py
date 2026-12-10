import pytest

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
