import pytest
from django.contrib import admin
from django.urls import reverse

from app.corporations import services as corp_services
from app.deals import services
from app.deals.admin import DealAdmin, LostReasonAdmin
from app.deals.models import Deal, LostReason
from app.people import services as people_services
from app.pipelines import services as pipeline_services
from app.tags import services as tag_services

pytestmark = pytest.mark.django_db


@pytest.fixture
def deal(team) -> Deal:
    owner = team["owner"]
    pipeline = pipeline_services.create_pipeline(actor=owner, name="Sales", stages=["New"])
    person = people_services.create_person(actor=owner, name="Ann")
    tag = tag_services.create_tag(actor=owner, name="Hot", entity="deal")
    return services.create_deal(
        actor=owner,
        name="Big deal",
        pipeline_id=pipeline.pk,
        stage_id=pipeline.stages.get().pk,
        person_id=person.pk,
        tag_ids=[tag.pk],
    )


def url(name, *args):
    return reverse(f"admin:deals_deal_{name}", args=args)


def action(client, name, objs):
    return client.post(
        url("changelist"),
        {"action": name, "_selected_action": [o.pk for o in objs]},
        follow=True,
    )


def test_registration():
    assert isinstance(admin.site._registry[Deal], DealAdmin)


def test_lost_reason_admin(admin_client, company):
    assert isinstance(admin.site._registry[LostReason], LostReasonAdmin)
    reason = LostReason.objects.create(company=company, name="Preço")
    changelist = reverse("admin:deals_lostreason_changelist")
    assert admin_client.get(changelist).status_code == 200
    assert (
        admin_client.get(reverse("admin:deals_lostreason_change", args=[reason.pk])).status_code
        == 200
    )
    result = admin_client.get(changelist, {"q": "Preç"}).context["cl"]
    assert list(result.result_list) == [reason]
    delete = reverse("admin:deals_lostreason_delete", args=[reason.pk])
    assert admin_client.get(delete).status_code == 403


def test_pages_load_and_add_disabled(admin_client, deal):
    assert admin_client.get(url("changelist")).status_code == 200
    page = admin_client.get(url("change", deal.pk))
    assert page.status_code == 200
    assert "Hot" in page.content.decode()
    assert admin_client.get(url("add")).status_code == 403


@pytest.mark.parametrize("term", ["Big deal", "Ann", "Acme"])
def test_search(admin_client, deal, term):
    result = admin_client.get(url("changelist"), {"q": term}).context["cl"].result_list
    assert list(result) == [deal]


def test_search_by_corporation(admin_client, team, deal):
    corp = corp_services.create_corporation(actor=team["owner"], name="Initech")
    services.update_deal(actor=team["owner"], deal_id=deal.pk, corporation_id=corp.pk)
    result = admin_client.get(url("changelist"), {"q": "Initech"}).context["cl"].result_list
    assert list(result) == [deal]


def test_status_filter(admin_client, deal):
    result = admin_client.get(url("changelist"), {"status__exact": "won"}).context["cl"]
    assert list(result.result_list) == []


def test_edit_name_value_owner_only(admin_client, team, deal):
    data = {"name": "Renamed", "value": "12.50", "owner": team["admin"].user_id, "status": "won"}
    assert admin_client.post(url("change", deal.pk), data).status_code == 302
    deal.refresh_from_db()
    assert (deal.name, str(deal.value), deal.owner_id) == (
        "Renamed",
        "12.50",
        team["admin"].user_id,
    )
    assert deal.status == "open"  # read-only in the admin


def test_hard_delete_disabled(admin_client, deal):
    assert admin_client.get(url("delete", deal.pk)).status_code == 403


def test_soft_delete_and_restore(admin_client, deal):
    action(admin_client, "soft_delete_selected", [deal])
    assert not Deal.objects.exists()
    action(admin_client, "restore_selected", [deal])
    assert Deal.objects.count() == 1


def test_restore_conflict_is_reported(admin_client, team, deal):
    services.delete_deal(actor=team["owner"], deal_id=deal.pk)
    people_services.delete_person(actor=team["owner"], person_id=deal.person_id)
    response = action(admin_client, "restore_selected", [deal])
    assert "Restore the person or corporation first." in response.content.decode()
    assert not Deal.objects.exists()
