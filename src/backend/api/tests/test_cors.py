"""The SPA calls the API from another origin (CORS via django-cors-headers)."""

import pytest
from django.test import override_settings

FRONTEND = "https://app.example.com"

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.usefixtures("_frontend_origin"),
]


@pytest.fixture
def _frontend_origin():
    with override_settings(CORS_ALLOWED_ORIGINS=[FRONTEND]):
        yield


def preflight(client, path, origin=FRONTEND, method="POST"):
    return client.options(
        path,
        HTTP_ORIGIN=origin,
        HTTP_ACCESS_CONTROL_REQUEST_METHOD=method,
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization,content-type",
    )


def test_preflight_from_the_frontend_is_allowed(client):
    response = preflight(client, "/api/token/pair")
    assert response.status_code == 200
    assert response["Access-Control-Allow-Origin"] == FRONTEND
    allowed = response["Access-Control-Allow-Headers"].lower()
    assert "authorization" in allowed
    assert "content-type" in allowed
    # Bearer tokens, not cookies: credentials stay off.
    assert "Access-Control-Allow-Credentials" not in response


def test_actual_request_gets_the_allow_origin_header(api_client):
    response = api_client.get("/api/users/me", HTTP_ORIGIN=FRONTEND)
    assert response.status_code == 200
    assert response["Access-Control-Allow-Origin"] == FRONTEND


def test_unknown_origin_gets_no_cors_headers(client):
    response = preflight(client, "/api/token/pair", origin="https://evil.example.com")
    assert "Access-Control-Allow-Origin" not in response


def test_admin_is_not_exposed(client):
    response = client.get("/admin/login/", HTTP_ORIGIN=FRONTEND)
    assert "Access-Control-Allow-Origin" not in response
