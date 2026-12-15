"""Activity business rules.

Activity types are managed by owners/admins (`Membership.can_manage`); any
member can read them. Any active member can create, edit, complete and delete
activities, like deals. All reads go through `for_tenant` / `get_for_tenant`.
"""

from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from typing import Any

from django.db import transaction
from django.db.models import Count, F, Q, QuerySet
from django.utils import timezone

from app.activities.models import Activity, ActivityType, Icon, Priority, ReminderMinutes
from app.common.exceptions import Conflict, InvalidData, NotAllowed, NotFound
from app.companies.models import Company, Membership
from app.companies.tenancy import get_for_tenant
from app.corporations.models import Corporation
from app.deals.models import Deal
from app.people.models import Person
from app.realtime.services import notify

DUPLICATE_TYPE = "An activity type with this name already exists."
TYPE_FIELDS = frozenset({"name", "icon", "position", "is_active"})
ACTIVITY_FIELDS = frozenset(
    {
        "type_id",
        "subject",
        "due_date",
        "due_time",
        "duration",
        "owner_id",
        "note",
        "priority",
        "location",
        "participant_ids",
        "reminder_minutes",
        "done",
        "pinned",
    }
)

# Changing any of these re-arms (or clears) `remind_at`; other edits keep a snooze.
REMINDER_TRIGGERS = frozenset({"due_date", "due_time", "reminder_minutes", "done", "owner_id"})

# Seeded into every new company (name, icon), in display order.
DEFAULT_TYPES: tuple[tuple[str, str], ...] = (
    ("Ligação", Icon.PHONE),
    ("Reunião", Icon.USERS),
    ("Tarefa", Icon.SQUARE_CHECK),
    ("Prazo", Icon.FLAG),
    ("E-mail", Icon.MAIL),
    ("WhatsApp", Icon.MESSAGE_CIRCLE),
)


# ---------- helpers ----------


def _require_manager(actor: Membership) -> None:
    if not actor.can_manage:
        raise NotAllowed("Only owners and admins can manage activity types.")


def _clean_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise InvalidData("The activity type name cannot be blank.")
    return name


def _check_icon(icon: str) -> str:
    if icon not in Icon.values:
        raise InvalidData("Invalid icon.")
    return icon


def _name_taken(actor: Membership, name: str, *, exclude_id: int | None = None) -> bool:
    taken = ActivityType.objects.for_tenant(actor).filter(name__iexact=name)
    if exclude_id is not None:
        taken = taken.exclude(pk=exclude_id)
    return taken.exists()


def _clean_subject(subject: str) -> str:
    subject = subject.strip()
    if not subject:
        raise InvalidData("The activity subject cannot be blank.")
    return subject


def _check_owner(actor: Membership, owner_id: int | None) -> None:
    if owner_id is None:
        return
    is_member = Membership.objects.active().filter(company_id=actor.company_id, user_id=owner_id)
    if not is_member.exists():
        raise InvalidData("Owner must be an active member of this company.")


def _check_participants(actor: Membership, participant_ids: Iterable[int]) -> list[int]:
    ids = set(participant_ids)
    found = set(Person.objects.for_tenant(actor).filter(pk__in=ids).values_list("pk", flat=True))
    if ids - found:
        raise InvalidData(f"Unknown people ids: {', '.join(map(str, sorted(ids - found)))}.")
    return sorted(ids)


def _check_type(actor: Membership, type_id: int) -> None:
    active = ActivityType.objects.for_tenant(actor).filter(pk=type_id, is_active=True)
    if not active.exists():
        raise InvalidData("Unknown or inactive activity type.")


def _check_choices(*, priority: str, reminder_minutes: int | None) -> None:
    if priority not in ("", *Priority.values):
        raise InvalidData("Invalid priority.")
    if reminder_minutes is not None and reminder_minutes not in ReminderMinutes.values:
        raise InvalidData("Invalid reminder.")


def _due_moment(due_date: date, due_time: time | None) -> datetime:
    naive = datetime.combine(due_date, due_time or time.min)
    return timezone.make_aware(naive, timezone.get_default_timezone())


NO_TIME = "A reminder needs a due time."
NOT_OWN = "You can only set reminders on your own activities."
SNOOZE_MINUTES = (5, 10)


def _remind_at(
    due_date: date, due_time: time | None, reminder_minutes: int | None, done: bool
) -> datetime | None:
    if reminder_minutes is None or due_time is None or done:
        return None
    return _due_moment(due_date, due_time) - timedelta(minutes=reminder_minutes)


def _refresh_counters(activity: Activity, *, stamp: dict[str, Any]) -> None:
    """Recompute the activity counters of the activity's deal, person and corporation.
    Every activity write goes through here, so it also tells the funnels that the
    deal's card (next activity, stagnation) changed."""
    _refresh_counters_of(
        [
            (Deal, "deal_id", activity.deal_id),
            (Person, "person_id", activity.person_id),
            (Corporation, "corporation_id", activity.corporation_id),
        ],
        stamp=stamp,
    )
    if activity.deal_id is not None:
        notify(activity.company_id, "deal", deal_id=activity.deal_id)


def _refresh_counters_of(
    targets: Iterable[tuple[type[Deal | Person | Corporation], str, int | None]],
    *,
    stamp: dict[str, Any],
) -> None:
    """Recompute the activity counters of the given records from the alive activities
    (never incremented, so they can't drift). `stamp` holds the last-updated/deleted
    fields to write alongside."""
    for model, field, pk in targets:
        if pk is None:
            continue
        mine = Activity.objects.filter(**{field: pk})
        totals = mine.aggregate(total=Count("pk"), done=Count("pk", filter=Q(done=True)))
        # The all-day (null time) rows sort first, i.e. at 00:00 of their day.
        next_up = (
            mine.filter(done=False)
            .order_by("due_date", F("due_time").asc(nulls_first=True))
            .values_list("due_date", "due_time")
            .first()
        )
        last_done = (
            mine.filter(done=True)
            .order_by("-due_date", F("due_time").desc(nulls_last=True))
            .values_list("due_date", "due_time")
            .first()
        )
        model.all_objects.filter(pk=pk).update(
            activities_count=totals["total"],
            done_activities_count=totals["done"],
            pending_activities_count=totals["total"] - totals["done"],
            next_activity_at=_due_moment(*next_up) if next_up else None,
            last_activity_at=_due_moment(*last_done) if last_done else None,
            **stamp,
        )


def follow_deal_links(
    deal: Deal, *, old_person_id: int | None, old_corporation_id: int | None
) -> None:
    """Point the deal's activities (deleted ones too, for a later restore) at the
    deal's current person and corporation, so they show in the right histories.
    Called by `update_deal` after it validated the new links."""
    if (deal.person_id, deal.corporation_id) == (old_person_id, old_corporation_id):
        return
    Activity.all_objects.filter(deal=deal).update(
        person_id=deal.person_id, corporation_id=deal.corporation_id
    )
    _refresh_counters_of(
        [
            (Person, "person_id", old_person_id),
            (Person, "person_id", deal.person_id),
            (Corporation, "corporation_id", old_corporation_id),
            (Corporation, "corporation_id", deal.corporation_id),
        ],
        stamp={},
    )


def _updated_by(user_id: int) -> dict[str, Any]:
    return {"last_activity_updated_at": timezone.now(), "last_activity_updated_by_id": user_id}


def _deleted_by(user_id: int | None) -> dict[str, Any]:
    return {"last_activity_deleted_at": timezone.now(), "last_activity_deleted_by_id": user_id}


# ---------- types ----------


def list_activity_types(
    actor: Membership, *, include_inactive: bool = False
) -> QuerySet[ActivityType]:
    types = ActivityType.objects.for_tenant(actor)
    return types if include_inactive else types.filter(is_active=True)


@transaction.atomic
def create_activity_type(
    *, actor: Membership, name: str, icon: str, position: int | None = None
) -> ActivityType:
    _require_manager(actor)
    name = _clean_name(name)
    _check_icon(icon)
    if _name_taken(actor, name):
        raise Conflict(DUPLICATE_TYPE)
    if position is None:
        last = ActivityType.objects.for_tenant(actor).order_by("-position").first()
        position = last.position + 1 if last else 0
    return ActivityType.objects.create(
        company=actor.company, name=name, icon=icon, position=position
    )


@transaction.atomic
def update_activity_type(*, actor: Membership, type_id: int, **fields: Any) -> ActivityType:
    _require_manager(actor)
    unknown = sorted(set(fields) - TYPE_FIELDS)
    if unknown:
        raise InvalidData(f"Unknown or read-only activity type fields: {', '.join(unknown)}.")
    activity_type = get_for_tenant(ActivityType, actor, type_id)
    if "name" in fields:
        fields["name"] = _clean_name(fields["name"])
        if _name_taken(actor, fields["name"], exclude_id=activity_type.pk):
            raise Conflict(DUPLICATE_TYPE)
    if "icon" in fields:
        _check_icon(fields["icon"])
    for key, value in fields.items():
        setattr(activity_type, key, value)
    activity_type.save(update_fields=[*fields, "updated_at"])
    return activity_type


@transaction.atomic
def create_default_activity_types(company: Company) -> list[ActivityType]:
    """Staff-level (no actor): seed a new company's activity types."""
    return [
        ActivityType.objects.create(company=company, name=name, icon=icon, position=position)
        for position, (name, icon) in enumerate(DEFAULT_TYPES)
    ]


# ---------- activities ----------


def _queryset(actor: Membership) -> QuerySet[Activity]:
    return (
        Activity.objects.for_tenant(actor)
        .select_related("type", "deal", "person", "corporation", "owner")
        .prefetch_related("participants")
    )


def list_activities(actor: Membership, *, filters: Q | None = None) -> QuerySet[Activity]:
    qs = _queryset(actor)
    return qs.filter(filters) if filters is not None else qs


def get_activity(actor: Membership, activity_id: int) -> Activity:
    activity = _queryset(actor).filter(pk=activity_id).first()
    if activity is None:
        raise NotFound("Activity not found.")
    return activity


@transaction.atomic
def create_activity(
    *,
    actor: Membership,
    deal_id: int,
    type_id: int,
    subject: str,
    due_date: date,
    due_time: time | None = None,
    duration: int | None = None,
    owner_id: int | None = None,
    note: str = "",
    priority: str = "",
    location: str = "",
    participant_ids: Iterable[int] = (),
    reminder_minutes: int | None = None,
) -> Activity:
    deal = get_for_tenant(Deal, actor, deal_id)
    subject = _clean_subject(subject)
    _check_type(actor, type_id)
    owner_id = owner_id if owner_id is not None else actor.user_id
    _check_owner(actor, owner_id)
    participants = _check_participants(actor, participant_ids)
    _check_choices(priority=priority, reminder_minutes=reminder_minutes)
    if reminder_minutes is not None:
        if due_time is None:
            raise InvalidData(NO_TIME)
        if owner_id != actor.user_id:
            raise InvalidData(NOT_OWN)
    activity = Activity.objects.create(
        company=actor.company,
        type_id=type_id,
        subject=subject,
        due_date=due_date,
        due_time=due_time,
        duration=duration,
        deal=deal,
        person_id=deal.person_id,
        corporation_id=deal.corporation_id,
        owner_id=owner_id,
        note=note,
        priority=priority,
        location=location,
        reminder_minutes=reminder_minutes,
        remind_at=_remind_at(due_date, due_time, reminder_minutes, False),
    )
    activity.participants.set(participants)
    # A new activity also counts as movement on the deal (the funnel's stagnation uses it).
    _refresh_counters(activity, stamp=_updated_by(actor.user_id))
    return get_activity(actor, activity.pk)


@transaction.atomic
def update_activity(*, actor: Membership, activity_id: int, **fields: Any) -> Activity:
    unknown = sorted(set(fields) - ACTIVITY_FIELDS)
    if unknown:
        raise InvalidData(f"Unknown or read-only activity fields: {', '.join(unknown)}.")
    activity = get_activity(actor, activity_id)
    if "type_id" in fields and fields["type_id"] != activity.type_id:
        _check_type(actor, fields["type_id"])
    if "owner_id" in fields:
        _check_owner(actor, fields["owner_id"])
    participants = (
        _check_participants(actor, fields.pop("participant_ids"))
        if "participant_ids" in fields
        else None
    )
    if "subject" in fields:
        fields["subject"] = _clean_subject(fields["subject"])
    _check_choices(
        priority=fields.get("priority", activity.priority),
        reminder_minutes=fields.get("reminder_minutes", activity.reminder_minutes),
    )
    owner_id = fields.get("owner_id", activity.owner_id)
    # Sending back the current reminder (a full form) isn't setting one.
    sets_reminder = fields.get("reminder_minutes") not in (None, activity.reminder_minutes)
    if sets_reminder and owner_id != actor.user_id:
        raise InvalidData(NOT_OWN)
    # Reminders are personal: a new owner starts without the previous owner's one.
    if owner_id != activity.owner_id and not sets_reminder:
        fields["reminder_minutes"] = None
    done = fields.get("done", activity.done)
    if done != activity.done:
        activity.done_at = timezone.now() if done else None
    pinned = fields.pop("pinned", None)
    if pinned is not None:
        activity.pinned_at = (activity.pinned_at or timezone.now()) if pinned else None
    for key, value in fields.items():
        setattr(activity, key, value)
    if activity.reminder_minutes is not None and activity.due_time is None:
        raise InvalidData(NO_TIME)
    if fields.keys() & REMINDER_TRIGGERS:
        activity.remind_at = _remind_at(
            activity.due_date, activity.due_time, activity.reminder_minutes, activity.done
        )
    activity.save()
    if participants is not None:
        activity.participants.set(participants)
    _refresh_counters(activity, stamp=_updated_by(actor.user_id))
    return get_activity(actor, activity.pk)


def _own_activity(actor: Membership, activity_id: int, denied: str) -> Activity:
    activity = get_activity(actor, activity_id)
    if activity.owner_id != actor.user_id:
        raise NotAllowed(denied)
    return activity


def snooze_reminder(*, actor: Membership, activity_id: int, minutes: int) -> Activity:
    activity = _own_activity(actor, activity_id, "Only the activity owner can snooze its reminder.")
    if activity.reminder_minutes is None or activity.done:
        raise InvalidData("This activity has no reminder to snooze.")
    if minutes not in SNOOZE_MINUTES:
        raise InvalidData("Invalid snooze.")
    activity.remind_at = timezone.now() + timedelta(minutes=minutes)
    activity.save(update_fields=["remind_at", "updated_at"])
    return get_activity(actor, activity_id)


def dismiss_reminder(*, actor: Membership, activity_id: int) -> Activity:
    activity = _own_activity(
        actor, activity_id, "Only the activity owner can dismiss its reminder."
    )
    activity.remind_at = None
    activity.save(update_fields=["remind_at", "updated_at"])
    return get_activity(actor, activity_id)


def delete_activity(*, actor: Membership, activity_id: int) -> None:
    activity = get_activity(actor, activity_id)
    _soft_delete(activity, user_id=actor.user_id)


@transaction.atomic
def _soft_delete(activity: Activity, *, user_id: int | None) -> None:
    activity.soft_delete()
    _refresh_counters(activity, stamp=_deleted_by(user_id))


def soft_delete_activity(activity: Activity) -> None:
    """Staff-level (no actor): used by the admin."""
    _soft_delete(activity, user_id=None)


@transaction.atomic
def restore_activity(activity: Activity) -> None:
    """Staff-level: bring a deleted activity back if its deal is alive."""
    if not Deal.objects.filter(pk=activity.deal_id).exists():
        raise Conflict("Restore the deal first.")
    activity.restore()
    _refresh_counters(activity, stamp={})
