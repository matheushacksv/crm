from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.activities import services
from app.activities.models import Activity, ActivityType
from app.common.exceptions import Conflict, InvalidData, NotAllowed, NotFound
from app.companies.models import Company, Role
from app.corporations.models import Corporation
from app.deals.models import Deal
from app.people.models import Person

pytestmark = pytest.mark.django_db
SP = ZoneInfo("America/Sao_Paulo")
D = date(2026, 3, 10)


def new(actor, deal, atype, **kw):
    kw.setdefault("subject", "Call")
    kw.setdefault("due_date", D)
    return services.create_activity(actor=actor, deal_id=deal.pk, type_id=atype.pk, **kw)


def counters(obj):
    obj = type(obj).all_objects.get(pk=obj.pk)
    return (
        obj.activities_count,
        obj.done_activities_count,
        obj.pending_activities_count,
        obj.next_activity_at,
        obj.last_activity_at,
    )


# ---------- types ----------

WRITERS = {"owner": True, "admin": True, "admin2": True, "member": False, "member2": False}


@pytest.mark.parametrize("who", WRITERS)
def test_type_role_matrix(team, who):
    actor = team[who]
    # any member can read
    assert services.list_activity_types(actor).count() == 0
    calls = [
        lambda: services.create_activity_type(actor=actor, name="X", icon="flag"),
        lambda: services.update_activity_type(actor=actor, type_id=1, name="Y"),
    ]
    for call in calls:
        if WRITERS[who]:
            continue
        with pytest.raises(NotAllowed):
            call()
    if WRITERS[who]:
        created = services.create_activity_type(actor=actor, name="X", icon="flag")
        assert services.update_activity_type(actor=actor, type_id=created.pk, name="Y").name == "Y"


def test_create_type_position_and_validation(actor):
    a = services.create_activity_type(actor=actor, name="  A ", icon="flag")
    b = services.create_activity_type(actor=actor, name="B", icon="mail")
    c = services.create_activity_type(actor=actor, name="C", icon="mail", position=0)
    assert (a.name, a.position, b.position, c.position) == ("A", 0, 1, 0)
    with pytest.raises(Conflict):
        services.create_activity_type(actor=actor, name="a", icon="flag")
    with pytest.raises(InvalidData):
        services.create_activity_type(actor=actor, name="  ", icon="flag")
    with pytest.raises(InvalidData):
        services.create_activity_type(actor=actor, name="Z", icon="nope")


def test_update_type(actor):
    a = services.create_activity_type(actor=actor, name="A", icon="flag")
    services.create_activity_type(actor=actor, name="B", icon="flag")
    updated = services.update_activity_type(
        actor=actor, type_id=a.pk, name="A2", icon="video", position=5, is_active=False
    )
    assert (updated.name, updated.icon, updated.position, updated.is_active) == (
        "A2",
        "video",
        5,
        False,
    )
    assert services.update_activity_type(actor=actor, type_id=a.pk, name="a2").name == "a2"  # self
    for bad, exc in (
        ({"name": "b"}, Conflict),
        ({"name": " "}, InvalidData),
        ({"icon": "x"}, InvalidData),
        ({"company": 1}, InvalidData),
    ):
        with pytest.raises(exc):
            services.update_activity_type(actor=actor, type_id=a.pk, **bad)


def test_type_isolation_and_listing(actor, activity_type):
    other = Company.objects.create(name="Other")
    ActivityType.objects.create(company=other, name="Call", icon="phone")  # same name elsewhere
    foreign = ActivityType.objects.create(company=other, name="F", icon="phone")
    with pytest.raises(NotFound):
        services.update_activity_type(actor=actor, type_id=foreign.pk, name="x")
    services.update_activity_type(actor=actor, type_id=activity_type.pk, is_active=False)
    assert list(services.list_activity_types(actor)) == []
    assert list(services.list_activity_types(actor, include_inactive=True)) == [activity_type]


def test_default_types(company):
    types = services.create_default_activity_types(company)
    assert [(t.name, t.icon, t.position) for t in types] == [
        ("Ligação", "phone", 0),
        ("Reunião", "users", 1),
        ("Tarefa", "square-check", 2),
        ("Prazo", "flag", 3),
        ("E-mail", "mail", 4),
        ("WhatsApp", "message-circle", 5),
    ]


# ---------- activities ----------


def test_create_links_person_only(actor, deal, activity_type, person):
    a = new(
        actor,
        deal,
        activity_type,
        note="n",
        priority="high",
        location="Zoom",
        reminder_minutes=15,
        due_time=time(8),
    )
    assert (a.deal, a.person, a.corporation, a.owner) == (deal, person, None, actor.user)
    assert (a.note, a.priority, a.location, a.reminder_minutes, a.due_time) == (
        "n",
        "high",
        "Zoom",
        15,
        time(8),
    )


def test_create_links_corporation_only(actor, make_deal, activity_type, corporation):
    a = new(actor, make_deal(corporation_id=corporation.pk), activity_type)
    assert (a.person, a.corporation) == (None, corporation)


def test_create_links_both(actor, make_deal, activity_type, person, corporation):
    a = new(actor, make_deal(person_id=person.pk, corporation_id=corporation.pk), activity_type)
    assert (a.person, a.corporation) == (person, corporation)
    assert counters(person)[0] == counters(corporation)[0] == 1


def test_create_participants_owner_subject(actor, team, deal, activity_type, person):
    guest = Person.objects.create(company=actor.company, name="Bob")
    a = new(
        actor,
        deal,
        activity_type,
        subject="  Hi ",
        participant_ids=[guest.pk],
        owner_id=team["member"].user_id,
    )
    assert (a.subject, list(a.participants.all()), a.owner_id) == (
        "Hi",
        [guest],
        team["member"].user_id,
    )


@pytest.mark.parametrize("who", ["owner", "admin", "member"])
def test_any_member_works_on_activities(team, who, deal, activity_type):
    actor = team[who]
    a = new(actor, deal, activity_type)
    services.update_activity(actor=actor, activity_id=a.pk, subject="x")
    services.delete_activity(actor=actor, activity_id=a.pk)
    assert not Activity.objects.exists()


def test_create_validation(actor, team, deal, activity_type):
    other = Company.objects.create(name="Other")
    foreign_type = ActivityType.objects.create(company=other, name="F", icon="flag")
    foreign_person = Person.objects.create(company=other, name="Eve")
    inactive = services.create_activity_type(actor=actor, name="Old", icon="flag")
    services.update_activity_type(actor=actor, type_id=inactive.pk, is_active=False)
    bad = [
        ({"subject": " "}, InvalidData),
        ({"type_id": foreign_type.pk}, InvalidData),
        ({"type_id": inactive.pk}, InvalidData),
        ({"participant_ids": [foreign_person.pk]}, InvalidData),
        ({"owner_id": 999999}, InvalidData),
        ({"priority": "urgent"}, InvalidData),
        ({"reminder_minutes": 7}, InvalidData),
    ]
    for kw, exc in bad:
        args = {
            "actor": actor,
            "deal_id": deal.pk,
            "type_id": activity_type.pk,
            "subject": "s",
            "due_date": D,
        }
        args.update(kw)
        with pytest.raises(exc):
            services.create_activity(**args)
    with pytest.raises(NotFound):
        services.create_activity(
            actor=actor, deal_id=999999, type_id=activity_type.pk, subject="s", due_date=D
        )
    assert not Activity.objects.exists()


def test_other_tenant_deal_and_activity_not_found(actor, activity_type, deal):
    other = Company.objects.create(name="Other")
    foreign_deal = Deal.all_objects.get(pk=deal.pk)
    foreign_deal.pk = None
    foreign_deal.company = other
    # a foreign actor can't see this company's deal or activities
    from app.accounts.models import User
    from app.companies.models import Membership

    stranger = Membership.objects.create(
        user=User.objects.create_user(email="s@example.com", password="x"),
        company=other,
        role=Role.OWNER,
    )
    with pytest.raises(NotFound):
        services.create_activity(
            actor=stranger, deal_id=deal.pk, type_id=activity_type.pk, subject="s", due_date=D
        )
    a = new(actor, deal, activity_type)
    with pytest.raises(NotFound):
        services.get_activity(stranger, a.pk)
    assert list(services.list_activities(stranger)) == []
    with pytest.raises(NotFound):
        services.delete_activity(actor=stranger, activity_id=a.pk)


def test_list_filters(actor, deal, activity_type):
    from django.db.models import Q

    a = new(actor, deal, activity_type, subject="one")
    new(actor, deal, activity_type, subject="two")
    assert list(services.list_activities(actor, filters=Q(subject="one"))) == [a]
    assert services.list_activities(actor).count() == 2


def test_update_fields(actor, team, deal, activity_type, person):
    a = new(actor, deal, activity_type)
    other_type = services.create_activity_type(actor=actor, name="Mtg", icon="users")
    guest = Person.objects.create(company=actor.company, name="Bob")
    u = services.update_activity(
        actor=actor,
        activity_id=a.pk,
        type_id=other_type.pk,
        subject=" New ",
        due_date=date(2026, 4, 1),
        due_time=time(9, 30),
        duration=45,
        owner_id=actor.user_id,
        note="x",
        priority="low",
        location="Room",
        participant_ids=[guest.pk],
        reminder_minutes=5,
    )
    assert (u.type, u.subject, u.due_time, u.duration, u.owner_id) == (
        other_type,
        "New",
        time(9, 30),
        45,
        actor.user_id,
    )
    assert (u.priority, u.reminder_minutes, list(u.participants.all())) == ("low", 5, [guest])
    assert (u.deal, u.person) == (deal, person)
    assert services.update_activity(actor=actor, activity_id=a.pk, owner_id=None).owner is None
    u = services.update_activity(actor=actor, activity_id=a.pk, priority="", reminder_minutes=None)
    assert (u.priority, u.reminder_minutes) == ("", None)


def test_update_rejects(actor, deal, activity_type):
    a = new(actor, deal, activity_type)
    for kw in ({"deal_id": 1}, {"person_id": 1}, {"corporation_id": 1}, {"bogus": 1}):
        with pytest.raises(InvalidData):
            services.update_activity(actor=actor, activity_id=a.pk, **kw)
    for kw in (
        {"subject": ""},
        {"priority": "x"},
        {"owner_id": 999999},
        {"participant_ids": [999999]},
    ):
        with pytest.raises(InvalidData):
            services.update_activity(actor=actor, activity_id=a.pk, **kw)


def test_inactive_type_rules(actor, deal, activity_type):
    a = new(actor, deal, activity_type)
    inactive = services.create_activity_type(actor=actor, name="Old", icon="flag")
    services.update_activity_type(actor=actor, type_id=inactive.pk, is_active=False)
    with pytest.raises(InvalidData):
        services.update_activity(actor=actor, activity_id=a.pk, type_id=inactive.pk)
    services.update_activity_type(actor=actor, type_id=activity_type.pk, is_active=False)
    # keeping the (now inactive) type it already has is fine
    u = services.update_activity(
        actor=actor, activity_id=a.pk, type_id=activity_type.pk, subject="x"
    )
    assert u.type == activity_type


def test_pin_keeps_first_time_and_unpin_clears(actor, deal, activity_type):
    a = new(actor, deal, activity_type)
    assert a.pinned_at is None
    first = services.update_activity(actor=actor, activity_id=a.pk, pinned=True).pinned_at
    assert first is not None
    again = services.update_activity(actor=actor, activity_id=a.pk, pinned=True)
    assert again.pinned_at == first
    both = services.update_activity(actor=actor, activity_id=a.pk, pinned=False, note="x")
    assert both.pinned_at is None
    assert both.note == "x"
    pinned_with = services.update_activity(actor=actor, activity_id=a.pk, pinned=True, note="y")
    assert pinned_with.pinned_at is not None
    assert pinned_with.note == "y"


def test_done_and_reopen(actor, deal, activity_type):
    a = new(actor, deal, activity_type)
    done = services.update_activity(actor=actor, activity_id=a.pk, done=True)
    assert done.done
    assert done.done_at is not None
    first = done.done_at
    again = services.update_activity(actor=actor, activity_id=a.pk, done=True)
    assert again.done_at == first
    reopened = services.update_activity(actor=actor, activity_id=a.pk, done=False)
    assert not reopened.done
    assert reopened.done_at is None


# ---------- counters ----------


def test_counters_through_the_lifecycle(actor, team, deal, activity_type, person):
    assert counters(deal) == (0, 0, 0, None, None)
    late = new(actor, deal, activity_type, due_date=date(2026, 3, 12), due_time=time(15, 0))
    allday = new(actor, deal, activity_type, due_date=date(2026, 3, 12))
    assert counters(deal) == (2, 0, 2, datetime(2026, 3, 12, 0, 0, tzinfo=SP), None)
    assert counters(person) == counters(deal)

    services.update_activity(actor=actor, activity_id=allday.pk, done=True)
    assert counters(deal) == (
        2,
        1,
        1,
        datetime(2026, 3, 12, 15, 0, tzinfo=SP),
        datetime(2026, 3, 12, 0, 0, tzinfo=SP),
    )

    services.update_activity(actor=actor, activity_id=late.pk, done=True)
    assert counters(deal) == (2, 2, 0, None, datetime(2026, 3, 12, 15, 0, tzinfo=SP))

    services.update_activity(actor=actor, activity_id=late.pk, done=False)
    assert counters(deal)[:3] == (2, 1, 1)

    services.delete_activity(actor=team["admin"], activity_id=late.pk)
    assert counters(deal) == (1, 1, 0, None, datetime(2026, 3, 12, 0, 0, tzinfo=SP))
    assert counters(person) == counters(deal)

    obj = Activity.all_objects.get(pk=late.pk)
    services.restore_activity(obj)
    assert counters(deal)[:3] == (2, 1, 1)


def test_updated_and_deleted_stamps(
    actor, team, deal, activity_type, person, corporation, make_deal
):
    both = make_deal(person_id=person.pk, corporation_id=corporation.pk)
    a = new(actor, both, activity_type)
    for obj in (both, person, corporation):
        o = type(obj).all_objects.get(pk=obj.pk)
        assert o.last_activity_updated_by == actor.user
        assert o.last_activity_updated_at
    services.update_activity(actor=team["admin"], activity_id=a.pk, note="x")
    for obj in (both, person, corporation):
        o = type(obj).all_objects.get(pk=obj.pk)
        assert o.last_activity_updated_by == team["admin"].user
        assert o.last_activity_updated_at
        assert o.last_activity_deleted_at is None
    services.delete_activity(actor=team["member"], activity_id=a.pk)
    for obj in (both, person, corporation):
        o = type(obj).all_objects.get(pk=obj.pk)
        assert o.last_activity_deleted_by == team["member"].user
        assert o.last_activity_deleted_at


def test_staff_soft_delete_and_restore(actor, deal, activity_type, person):
    a = new(actor, deal, activity_type)
    services.soft_delete_activity(a)
    assert not Activity.objects.exists()
    assert counters(deal)[0] == 0
    assert Deal.all_objects.get(pk=deal.pk).last_activity_deleted_by is None
    assert Deal.all_objects.get(pk=deal.pk).last_activity_deleted_at is not None
    services.restore_activity(a)
    assert Activity.objects.count() == 1
    assert counters(person)[0] == 1


def test_restore_needs_alive_deal(actor, deal, activity_type):
    from app.deals import services as deal_services

    a = new(actor, deal, activity_type)
    services.soft_delete_activity(a)
    deal_services.soft_delete_deal(deal)
    with pytest.raises(Conflict):
        services.restore_activity(a)


def test_corporation_untouched_when_absent(actor, deal, activity_type, corporation):
    new(actor, deal, activity_type)
    assert Corporation.all_objects.get(pk=corporation.pk).activities_count == 0


# ---------- following the deal's links ----------


def test_activities_follow_the_deal_links(actor, deal, activity_type, person, corporation):
    from app.deals import services as deal_services

    alive = new(actor, deal, activity_type)
    deleted = new(actor, deal, activity_type)
    services.soft_delete_activity(deleted)

    deal_services.update_deal(actor=actor, deal_id=deal.pk, corporation_id=corporation.pk)
    links = set(Activity.all_objects.values_list("person_id", "corporation_id"))
    assert links == {(person.pk, corporation.pk)}
    assert counters(corporation)[0] == 1

    deal_services.update_deal(actor=actor, deal_id=deal.pk, person_id=None)
    assert Activity.all_objects.get(pk=alive.pk).person_id is None
    assert counters(person)[0] == 0
    assert counters(corporation)[0] == 1


def test_unchanged_links_leave_activities_alone(actor, deal, activity_type, person):
    from app.deals import services as deal_services

    a = new(actor, deal, activity_type)
    deal_services.update_deal(actor=actor, deal_id=deal.pk, name="Renamed")
    assert Activity.objects.get(pk=a.pk).updated_at == a.updated_at
