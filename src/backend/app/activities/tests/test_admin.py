import pytest
from django.contrib import admin
from django.urls import reverse

from app.activities import services
from app.activities.admin import ActivityAdmin, ActivityTypeAdmin
from app.activities.models import Activity, ActivityType

pytestmark = pytest.mark.django_db


@pytest.fixture
def activity(actor, deal, activity_type):
    return services.create_activity(
        actor=actor,
        deal_id=deal.pk,
        type_id=activity_type.pk,
        subject="Call Ann",
        due_date="2026-03-10",
    )


def url(model, name, *args):
    return reverse(f"admin:activities_{model}_{name}", args=args)


def action(client, name, objs):
    return client.post(
        url("activity", "changelist"),
        {"action": name, "_selected_action": [o.pk for o in objs]},
        follow=True,
    )


def test_registration():
    assert isinstance(admin.site._registry[Activity], ActivityAdmin)
    assert isinstance(admin.site._registry[ActivityType], ActivityTypeAdmin)


def test_type_pages_search_and_no_delete(admin_client, activity_type):
    assert admin_client.get(url("activitytype", "changelist")).status_code == 200
    assert admin_client.get(url("activitytype", "change", activity_type.pk)).status_code == 200
    result = admin_client.get(url("activitytype", "changelist"), {"q": "Call"}).context["cl"]
    assert list(result.result_list) == [activity_type]
    assert admin_client.get(url("activitytype", "delete", activity_type.pk)).status_code == 403


def test_type_add_and_duplicate(admin_client, company, activity_type):
    data = {
        "company": company.pk,
        "name": "Visit",
        "icon": "map-pin",
        "position": 3,
        "is_active": "on",
    }
    assert admin_client.post(url("activitytype", "add"), data).status_code == 302
    assert ActivityType.objects.filter(name="Visit").exists()
    data["name"] = "CALL"
    response = admin_client.post(url("activitytype", "add"), data)
    assert response.status_code == 200
    assert "already exists" in response.content.decode()


def test_activity_pages_search_and_add_disabled(admin_client, activity):
    assert admin_client.get(url("activity", "changelist")).status_code == 200
    assert admin_client.get(url("activity", "change", activity.pk)).status_code == 200
    assert admin_client.get(url("activity", "add")).status_code == 403
    assert admin_client.get(url("activity", "delete", activity.pk)).status_code == 403
    for term in ("Call Ann", "Ann", "Acme"):
        result = admin_client.get(url("activity", "changelist"), {"q": term}).context["cl"]
        assert list(result.result_list) == [activity]


def test_edit_non_counter_fields(admin_client, team, activity):
    data = {
        "subject": "Renamed",
        "note": "n",
        "priority": "high",
        "location": "x",
        "owner": team["admin"].user_id,
    }
    assert admin_client.post(url("activity", "change", activity.pk), data).status_code == 302
    activity.refresh_from_db()
    assert (activity.subject, activity.priority) == ("Renamed", "high")
    assert activity.owner_id != team["admin"].user_id  # read-only: it'd drop the owner's reminder
    assert not activity.done  # read-only


def test_participants_shown(admin_client, actor, activity):
    from app.people.models import Person

    guest = Person.objects.create(company=actor.company, name="Zed Guest")
    activity.participants.add(guest)
    assert "Zed Guest" in admin_client.get(url("activity", "change", activity.pk)).content.decode()


def test_soft_delete_and_restore_update_counters(admin_client, activity, deal):
    action(admin_client, "soft_delete_selected", [activity])
    assert not Activity.objects.exists()
    assert deal.__class__.all_objects.get(pk=deal.pk).activities_count == 0
    action(admin_client, "restore_selected", [activity])
    assert Activity.objects.count() == 1
    assert deal.__class__.all_objects.get(pk=deal.pk).activities_count == 1


def test_restore_conflict_is_reported(admin_client, activity, deal):
    from app.deals import services as deal_services

    services.soft_delete_activity(activity)
    deal_services.soft_delete_deal(deal)
    response = action(admin_client, "restore_selected", [activity])
    assert "Restore the deal first." in response.content.decode()


def test_remind_at_is_read_only():
    assert "remind_at" in ActivityAdmin(Activity, admin.site).readonly_fields
