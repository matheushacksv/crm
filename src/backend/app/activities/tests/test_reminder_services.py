from datetime import date, datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from app.activities import services
from app.common.exceptions import InvalidData, NotAllowed, NotFound

pytestmark = pytest.mark.django_db
SP = ZoneInfo("America/Sao_Paulo")
D = date(2026, 3, 10)
NOW = datetime(2026, 3, 1, 12, 0, tzinfo=SP)


@pytest.fixture
def new(actor, deal, activity_type):
    def make(who=None, **kw):
        kw.setdefault("subject", "Call")
        kw.setdefault("due_date", D)
        kw.setdefault("due_time", time(14, 30))
        kw.setdefault("reminder_minutes", 15)
        return services.create_activity(
            actor=who or actor, deal_id=deal.pk, type_id=activity_type.pk, **kw
        )

    return make


def test_create_computes_remind_at(new):
    assert new().remind_at == datetime(2026, 3, 10, 14, 15, tzinfo=SP)


def test_create_without_reminder_has_none(new):
    assert new(reminder_minutes=None).remind_at is None
    assert new(reminder_minutes=None, due_time=None).remind_at is None


def test_create_reminder_needs_time(new):
    with pytest.raises(InvalidData, match="needs a due time"):
        new(due_time=None)


def test_create_reminder_only_on_own_activity(new, team):
    with pytest.raises(InvalidData, match="your own"):
        new(owner_id=team["admin"].user_id)


def test_update_reminder_on_someone_elses_activity(new, team, actor):
    act = new(reminder_minutes=None, owner_id=team["admin"].user_id)
    with pytest.raises(InvalidData, match="your own"):
        services.update_activity(actor=actor, activity_id=act.pk, reminder_minutes=10)


def test_update_reminder_and_owner_together_is_rejected(new, team, actor):
    act = new()
    with pytest.raises(InvalidData, match="your own"):
        services.update_activity(
            actor=actor,
            activity_id=act.pk,
            owner_id=team["admin"].user_id,
            reminder_minutes=10,
        )


@pytest.mark.parametrize("owner", ["admin", None])
def test_reassigning_clears_reminder(new, team, actor, owner):
    act = new()
    owner_id = team[owner].user_id if owner else None
    act = services.update_activity(actor=actor, activity_id=act.pk, owner_id=owner_id)
    assert (act.reminder_minutes, act.remind_at) == (None, None)


def test_reassigning_to_self_keeps_reminder(new, team, actor):
    act = new()
    act = services.update_activity(actor=actor, activity_id=act.pk, owner_id=actor.user_id)
    assert (act.reminder_minutes, act.remind_at) == (15, datetime(2026, 3, 10, 14, 15, tzinfo=SP))


def test_non_owner_editing_other_fields_keeps_reminder(new, team):
    act = new()
    # The whole form comes back, current reminder included.
    act = services.update_activity(
        actor=team["admin"], activity_id=act.pk, subject="New", reminder_minutes=15
    )
    assert (act.subject, act.reminder_minutes) == ("New", 15)
    assert act.remind_at == datetime(2026, 3, 10, 14, 15, tzinfo=SP)


def test_reassigning_with_the_current_reminder_still_clears_it(new, team, actor):
    act = new()
    act = services.update_activity(
        actor=actor, activity_id=act.pk, owner_id=team["admin"].user_id, reminder_minutes=15
    )
    assert (act.reminder_minutes, act.remind_at) == (None, None)


def test_reassigning_someone_elses_activity_to_a_third_person_clears_it(new, team):
    act = new()
    act = services.update_activity(
        actor=team["admin"], activity_id=act.pk, owner_id=team["member"].user_id
    )
    assert (act.owner_id, act.reminder_minutes) == (team["member"].user_id, None)


def test_taking_over_an_activity_drops_the_previous_owners_reminder(new, team):
    act = new()
    act = services.update_activity(
        actor=team["admin"], activity_id=act.pk, owner_id=team["admin"].user_id
    )
    assert (act.reminder_minutes, act.remind_at) == (None, None)


def test_taking_over_with_an_own_reminder(new, team):
    act = new()
    act = services.update_activity(
        actor=team["admin"],
        activity_id=act.pk,
        owner_id=team["admin"].user_id,
        reminder_minutes=60,
    )
    assert act.remind_at == datetime(2026, 3, 10, 13, 30, tzinfo=SP)


def test_update_reminder_needs_time(new, actor):
    act = new(reminder_minutes=None, due_time=None)
    with pytest.raises(InvalidData, match="needs a due time"):
        services.update_activity(actor=actor, activity_id=act.pk, reminder_minutes=5)
    act = new()
    with pytest.raises(InvalidData, match="needs a due time"):
        services.update_activity(actor=actor, activity_id=act.pk, due_time=None)


def test_changing_due_time_or_reminder_recomputes(new, actor):
    act = new()
    act = services.update_activity(actor=actor, activity_id=act.pk, due_time=time(16, 0))
    assert act.remind_at == datetime(2026, 3, 10, 15, 45, tzinfo=SP)
    act = services.update_activity(actor=actor, activity_id=act.pk, reminder_minutes=60)
    assert act.remind_at == datetime(2026, 3, 10, 15, 0, tzinfo=SP)
    act = services.update_activity(actor=actor, activity_id=act.pk, reminder_minutes=None)
    assert act.remind_at is None


def test_done_clears_and_reopen_rearms(new, actor):
    act = new()
    act = services.update_activity(actor=actor, activity_id=act.pk, done=True)
    assert act.remind_at is None
    act = services.update_activity(actor=actor, activity_id=act.pk, done=False)
    assert act.remind_at == datetime(2026, 3, 10, 14, 15, tzinfo=SP)


def test_remind_at_is_read_only(new, actor):
    act = new()
    with pytest.raises(InvalidData, match="remind_at"):
        services.update_activity(actor=actor, activity_id=act.pk, remind_at=NOW)


@pytest.mark.parametrize("minutes", [5, 10])
def test_snooze(new, actor, minutes):
    act = new()
    with patch("django.utils.timezone.now", return_value=NOW):
        act = services.snooze_reminder(actor=actor, activity_id=act.pk, minutes=minutes)
    assert act.remind_at == NOW + timedelta(minutes=minutes)


def test_unrelated_update_keeps_snooze(new, actor):
    act = new()
    with patch("django.utils.timezone.now", return_value=NOW):
        services.snooze_reminder(actor=actor, activity_id=act.pk, minutes=5)
    act = services.update_activity(actor=actor, activity_id=act.pk, subject="Other")
    assert act.remind_at == NOW + timedelta(minutes=5)


def test_snooze_rules(new, team, actor):
    act = new()
    with pytest.raises(NotAllowed):
        services.snooze_reminder(actor=team["admin"], activity_id=act.pk, minutes=5)
    with pytest.raises(InvalidData, match="Invalid snooze"):
        services.snooze_reminder(actor=actor, activity_id=act.pk, minutes=7)
    plain = new(reminder_minutes=None)
    with pytest.raises(InvalidData, match="no reminder"):
        services.snooze_reminder(actor=actor, activity_id=plain.pk, minutes=5)
    done = services.update_activity(actor=actor, activity_id=act.pk, done=True)
    with pytest.raises(InvalidData, match="no reminder"):
        services.snooze_reminder(actor=actor, activity_id=done.pk, minutes=5)


def test_dismiss(new, team, actor):
    act = new()
    with pytest.raises(NotAllowed):
        services.dismiss_reminder(actor=team["admin"], activity_id=act.pk)
    for _ in range(2):  # idempotent
        act = services.dismiss_reminder(actor=actor, activity_id=act.pk)
        assert (act.remind_at, act.reminder_minutes) == (None, 15)


def test_snooze_and_dismiss_are_tenant_scoped(new, make_user, make_membership):
    from app.companies.models import Company, Role

    act = new()
    other = make_membership(
        make_user("x@example.com"), Company.objects.create(name="G"), Role.OWNER
    )
    with pytest.raises(NotFound):
        services.snooze_reminder(actor=other, activity_id=act.pk, minutes=5)
    with pytest.raises(NotFound):
        services.dismiss_reminder(actor=other, activity_id=act.pk)
