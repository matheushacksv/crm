"""The OpenAPI schema must keep rendering: a django-ninja / ninja-extra version
mismatch once broke it with a 500 while every endpoint test still passed."""

import pytest


@pytest.mark.django_db
def test_openapi_schema_renders(client):
    response = client.get("/api/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/health" in paths
    assert "/api/companies/{company_id}/pipelines" in paths


@pytest.mark.django_db
def test_docs_page_renders(client):
    assert client.get("/api/docs").status_code == 200
