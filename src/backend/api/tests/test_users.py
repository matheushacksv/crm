import pytest

from app.accounts.models import User
from app.companies.models import Role

pytestmark = pytest.mark.django_db

URL = "/api/users"
ME = "/api/users/me"
CHANGE_PASSWORD = "/api/users/me/change-password"
STRONG = "Outr@-Senha-F0rte"


class TestRegister:
    def test_is_public_and_returns_201(self, client):
        response = client.post(
            URL,
            {"email": "Ana@Example.com", "password": STRONG, "name": "Ana"},
            content_type="application/json",
        )
        assert response.status_code == 201
        body = response.json()
        assert set(body) == {"id", "email", "name", "joined_at"}
        assert body["email"] == "ana@example.com"
        assert "password" not in body

    def test_registered_user_can_log_in(self, client):
        client.post(
            URL, {"email": "ana@example.com", "password": STRONG}, content_type="application/json"
        )
        response = client.post(
            "/api/token/pair",
            {"email": "ana@example.com", "password": STRONG},
            content_type="application/json",
        )
        assert response.status_code == 200

    def test_weak_password_returns_422_with_reasons(self, client):
        response = client.post(
            URL, {"email": "ana@example.com", "password": "123"}, content_type="application/json"
        )
        assert response.status_code == 422
        assert isinstance(response.json()["detail"], list)

    def test_invalid_email_returns_422(self, client):
        response = client.post(
            URL, {"email": "nope", "password": STRONG}, content_type="application/json"
        )
        assert response.status_code == 422

    def test_duplicate_returns_409(self, client, user):
        response = client.post(
            URL, {"email": user.email, "password": STRONG}, content_type="application/json"
        )
        assert response.status_code == 409

    def test_missing_fields_returns_422(self, client):
        assert client.post(URL, {}, content_type="application/json").status_code == 422


class TestMe:
    @pytest.mark.parametrize(
        ("method", "url"),
        [("get", ME), ("patch", ME), ("delete", ME), ("post", CHANGE_PASSWORD)],
    )
    def test_requires_token(self, client, method, url):
        assert getattr(client, method)(url, content_type="application/json").status_code == 401

    def test_get_me(self, api_client, user):
        response = api_client.get(ME)
        assert response.status_code == 200
        assert response.json()["id"] == user.pk

    def test_patch_name(self, api_client, user):
        response = api_client.patch(ME, {"name": " Ana "}, content_type="application/json")
        assert response.status_code == 200
        assert response.json()["name"] == "Ana"

    def test_patch_null_clears_name(self, api_client, user):
        user.name = "Ana"
        user.save()
        response = api_client.patch(ME, {"name": None}, content_type="application/json")
        assert response.json()["name"] is None

    def test_patch_empty_body_keeps_name(self, api_client, user):
        user.name = "Ana"
        user.save()
        response = api_client.patch(ME, {}, content_type="application/json")
        assert response.json()["name"] == "Ana"

    def test_patch_rejects_long_name(self, api_client):
        response = api_client.patch(ME, {"name": "a" * 101}, content_type="application/json")
        assert response.status_code == 422


class TestChangePassword:
    def test_changes_password(self, api_client, user, password):
        response = api_client.post(
            CHANGE_PASSWORD,
            {"current_password": password, "new_password": STRONG},
            content_type="application/json",
        )
        assert response.status_code == 204
        user.refresh_from_db()
        assert user.check_password(STRONG)

    def test_wrong_current_password_returns_422(self, api_client):
        response = api_client.post(
            CHANGE_PASSWORD,
            {"current_password": "wrong", "new_password": STRONG},
            content_type="application/json",
        )
        assert response.status_code == 422


class TestDeleteMe:
    def test_deactivates_and_revokes_access(self, api_client, user):
        assert api_client.delete(ME).status_code == 204
        user.refresh_from_db()
        assert user.is_active is False
        assert api_client.get(ME).status_code == 401

    def test_owner_gets_409(self, api_client, user, company, make_membership):
        make_membership(user, company, Role.OWNER)
        response = api_client.delete(ME)
        assert response.status_code == 409
        assert User.objects.get(pk=user.pk).is_active is True
