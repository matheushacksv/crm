import pytest
from django.contrib import admin
from django.urls import reverse

from app.tags import services
from app.tags.admin import TagAdmin
from app.tags.models import Tag

pytestmark = pytest.mark.django_db


@pytest.fixture
def tag(team) -> Tag:
    return services.create_tag(actor=team["owner"], name="VIP")


def url(name, *args):
    return reverse(f"admin:tags_tag_{name}", args=args)


def action(client, name, objs):
    return client.post(
        url("changelist"),
        {"action": name, "_selected_action": [o.pk for o in objs]},
        follow=True,
    )


def test_registration():
    assert isinstance(admin.site._registry[Tag], TagAdmin)


def test_pages_load(admin_client, tag):
    for name, args in [("changelist", ()), ("add", ()), ("change", (tag.pk,))]:
        assert admin_client.get(url(name, *args)).status_code == 200, name


@pytest.mark.parametrize("term", ["VIP", "Acme"])
def test_search(admin_client, tag, term):
    response = admin_client.get(url("changelist"), {"q": term})
    assert list(response.context["cl"].result_list) == [tag]


def test_deleted_filter_and_visibility(admin_client, team, tag):
    services.delete_tag(actor=team["owner"], tag_id=tag.pk)
    response = admin_client.get(url("changelist"), {"deleted": "yes"})
    assert list(response.context["cl"].result_list) == [tag]
    assert admin_client.get(url("change", tag.pk)).status_code == 200


def test_hard_delete_is_disabled(admin_client, tag):
    assert admin_client.get(url("delete", tag.pk)).status_code == 403


def test_soft_delete_and_restore(admin_client, tag):
    action(admin_client, "soft_delete_selected", [tag])
    assert not Tag.objects.exists()
    action(admin_client, "restore_selected", [tag])
    assert Tag.objects.count() == 1


def test_restore_name_clash_is_reported(admin_client, team, tag):
    services.delete_tag(actor=team["owner"], tag_id=tag.pk)
    services.create_tag(actor=team["owner"], name="vip")
    response = action(admin_client, "restore_selected", [tag])
    assert "already exists" in response.content.decode()
    assert Tag.all_objects.get(pk=tag.pk).is_deleted


def test_add_tag(admin_client, company):
    data = {"company": company.pk, "name": "New", "color": "#123456", "entity": "person"}
    assert admin_client.post(url("add"), data).status_code == 302
    assert Tag.objects.get(name="New").owner is None


def test_duplicate_name_is_rejected_by_form(admin_client, tag):
    data = {"company": tag.company_id, "name": "vip", "color": "#123456", "entity": "person"}
    assert admin_client.post(url("add"), data).status_code == 200
    assert Tag.objects.count() == 1
