import pytest
from django.contrib import admin
from django.urls import reverse

from app.filters import services
from app.filters.admin import SavedFilterAdmin
from app.filters.models import FilterFavorite, SavedFilter

pytestmark = pytest.mark.django_db


@pytest.fixture
def saved(team) -> SavedFilter:
    return services.create_filter(
        actor=team["owner"], name="Hot", visibility="company", conditions={}
    )


def url(name, *args):
    return reverse(f"admin:filters_savedfilter_{name}", args=args)


def action(client, name, objs):
    return client.post(
        url("changelist"),
        {"action": name, "_selected_action": [o.pk for o in objs]},
        follow=True,
    )


def test_registration():
    assert isinstance(admin.site._registry[SavedFilter], SavedFilterAdmin)


def test_pages_load(admin_client, saved):
    for name, args in [("changelist", ()), ("add", ()), ("change", (saved.pk,))]:
        assert admin_client.get(url(name, *args)).status_code == 200, name


def test_search_and_hard_delete(admin_client, saved):
    response = admin_client.get(url("changelist"), {"q": "Hot"})
    assert list(response.context["cl"].result_list) == [saved]
    assert admin_client.get(url("delete", saved.pk)).status_code == 403


def test_soft_delete_and_restore(admin_client, saved):
    action(admin_client, "soft_delete_selected", [saved])
    assert not SavedFilter.objects.exists()
    action(admin_client, "restore_selected", [saved])
    assert SavedFilter.objects.count() == 1


def test_add(admin_client, team):
    data = {
        "company": team["owner"].company_id,
        "name": "N",
        "visibility": "private",
        "scope": "funnel",
    }
    assert admin_client.post(url("add"), data).status_code == 302
    assert SavedFilter.objects.get(name="N").conditions == {}


def test_favorite_model_str(team):
    assert str(FilterFavorite(membership=team["owner"], key="won")) == "won"
    assert str(SavedFilter(name="A")) == "A"
