import pytest
from django.contrib import admin
from django.urls import reverse

from app.common.tests.admin_helpers import inline_data
from app.corporations import services
from app.corporations.admin import CorporationAdmin
from app.corporations.models import Corporation

pytestmark = pytest.mark.django_db

CNPJ = "11222333000181"


@pytest.fixture
def corp(team) -> Corporation:
    return services.create_corporation(
        actor=team["owner"],
        name="Acme SA",
        cnpj=CNPJ,
        city="Recife",
        state="PE",
        phones=[{"number": "11999998888"}],
        emails=[{"email": "contact@acme.com"}],
    )


def url(name, *args):
    return reverse(f"admin:corporations_corporation_{name}", args=args)


def action(client, name, objs):
    return client.post(
        url("changelist"),
        {"action": name, "_selected_action": [o.pk for o in objs]},
        follow=True,
    )


def no_inlines():
    return inline_data("phones", [], 0) | inline_data("emails", [], 0)


def test_registration():
    assert isinstance(admin.site._registry[Corporation], CorporationAdmin)


def test_pages_load(admin_client, corp):
    for name, args in [("changelist", ()), ("add", ()), ("change", (corp.pk,))]:
        assert admin_client.get(url(name, *args)).status_code == 200, name


@pytest.mark.parametrize("term", ["Acme SA", CNPJ, "+5511999998888", "contact@acme.com", "Acme"])
def test_search(admin_client, corp, term):
    response = admin_client.get(url("changelist"), {"q": term})
    assert list(response.context["cl"].result_list) == [corp]


def test_state_filter(admin_client, corp):
    response = admin_client.get(url("changelist"), {"state__exact": "SP"})
    assert list(response.context["cl"].result_list) == []


def test_deleted_filter_and_hard_delete(admin_client, team, corp):
    services.delete_corporation(actor=team["owner"], corporation_id=corp.pk)
    response = admin_client.get(url("changelist"), {"deleted": "yes"})
    assert list(response.context["cl"].result_list) == [corp]
    assert admin_client.get(url("delete", corp.pk)).status_code == 403


def test_soft_delete_and_restore(admin_client, corp):
    action(admin_client, "soft_delete_selected", [corp])
    assert not Corporation.objects.exists()
    action(admin_client, "restore_selected", [corp])
    assert Corporation.objects.count() == 1


def test_restore_conflict_is_reported(admin_client, team, corp):
    services.delete_corporation(actor=team["owner"], corporation_id=corp.pk)
    services.create_corporation(actor=team["owner"], name="n", cnpj=CNPJ)
    response = action(admin_client, "restore_selected", [corp])
    assert "CNPJ already exists" in response.content.decode()


def test_add_corporation_with_owner(admin_client, team):
    data = {
        "company": team["owner"].company_id,
        "name": "Globex",
        "state": "SP",
        "owner": team["admin"].user_id,
    } | no_inlines()
    assert admin_client.post(url("add"), data).status_code == 302
    assert Corporation.objects.get(name="Globex").owner == team["admin"].user


def test_duplicate_cnpj_rejected_by_form(admin_client, corp):
    data = {"company": corp.company_id, "name": "x", "cnpj": CNPJ} | no_inlines()
    assert admin_client.post(url("add"), data).status_code == 200
    assert Corporation.objects.count() == 1


def test_tags_and_contacts_are_read_only(admin_client, team, corp):
    from app.tags.services import create_tag

    tag = create_tag(actor=team["owner"], name="VIP", entity="corporation")
    services.update_corporation(actor=team["owner"], corporation_id=corp.pk, tag_ids=[tag.pk])
    page = admin_client.get(url("change", corp.pk)).content.decode()
    assert "VIP" in page
    ma = CorporationAdmin(Corporation, admin.site)
    assert ma.tag_names(Corporation.objects.get(pk=corp.pk)) == "VIP"
    inline = CorporationAdmin.inlines[0](Corporation, admin.site)
    assert not inline.has_add_permission(None)
    assert not inline.has_change_permission(None)
    assert not inline.has_delete_permission(None)
