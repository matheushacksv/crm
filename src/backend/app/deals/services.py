"""Deal business rules.

For now any active member of the company can do everything; role-based
permissions will be added in a later PR. All reads go through
`for_tenant` / `get_for_tenant`.
"""

from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from typing import Any

import pghistory
from django.apps import apps
from django.db import transaction
from django.db.models import (
    BooleanField,
    Case,
    Count,
    F,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Sum,
    Value,
    When,
)
from django.utils import timezone

from app.activities.models import Activity
from app.activities.services import follow_deal_links
from app.common.exceptions import Conflict, InvalidData, NotAllowed, NotFound
from app.companies.models import Company, Membership
from app.companies.tenancy import get_for_tenant
from app.corporations.models import Corporation
from app.customfields.models import FieldEntity
from app.customfields.services import clean_values, missing_required_fields
from app.deals.conditions import conditions_q
from app.deals.models import Currency, Deal, DealStatus, LostReason
from app.people.models import Person
from app.pipelines.models import Pipeline, Stage
from app.realtime.services import notify
from app.tags.models import Tag, TagEntity

NEEDS_CONTACT = "A deal needs a person or a corporation."
DEAL_FIELDS = frozenset(
    {
        "name",
        "value",
        "currency",
        "pipeline_id",
        "stage_id",
        "person_id",
        "corporation_id",
        "owner_id",
        "tag_ids",
        "status",
        "lost_reason",
        "lost_reason_detail",
        "lost_note",
        "custom_fields",
    }
)

MAX_BULK = 1000

# Seeded into every new company, in display order.
DEFAULT_LOST_REASONS = (
    "Preço",
    "Concorrência",
    "Sem resposta",
    "Sem orçamento",
    "Sem interesse",
    "Momento errado",
    "Desqualificado",
    "Outro",
)


def _clean_name(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise InvalidData("The deal name cannot be blank.")
    return name


def _check_value(value: Decimal) -> Decimal:
    if value < 0:
        raise InvalidData("value cannot be negative.")
    return value


def _check_currency(currency: str) -> str:
    if currency not in Currency.values:
        raise InvalidData("Invalid currency.")
    return currency


def _check_owner(actor: Membership, owner_id: int | None) -> None:
    if owner_id is None:
        return
    is_member = Membership.objects.active().filter(company_id=actor.company_id, user_id=owner_id)
    if not is_member.exists():
        raise InvalidData("Owner must be an active member of this company.")


def _check_tags(actor: Membership, tag_ids: Iterable[int]) -> list[int]:
    ids = set(tag_ids)
    deal_tags = Tag.objects.for_tenant(actor).filter(entity=TagEntity.DEAL, pk__in=ids)
    found = set(deal_tags.values_list("pk", flat=True))
    if ids - found:
        raise InvalidData(f"Unknown tag ids: {', '.join(map(str, sorted(ids - found)))}.")
    return sorted(ids)


def _check_pipeline_and_stage(actor: Membership, pipeline_id: int, stage_id: int) -> None:
    if not Pipeline.objects.for_tenant(actor).filter(pk=pipeline_id).exists():
        raise InvalidData("Unknown pipeline.")
    if not Stage.objects.for_tenant(actor).filter(pk=stage_id, pipeline_id=pipeline_id).exists():
        raise InvalidData("The stage must belong to the pipeline.")


def _check_required_fields(deal: Deal) -> None:
    """Called once the deal is saved in its final state, inside the transaction:
    raising rolls the whole write back."""
    names = missing_required_fields(deal, deal.stage)
    if names:
        raise InvalidData(f"Fill in the required fields for this stage: {', '.join(names)}.")


def _check_links(actor: Membership, person_id: int | None, corporation_id: int | None) -> None:
    if person_id is None and corporation_id is None:
        raise InvalidData(NEEDS_CONTACT)
    if person_id is not None and not Person.objects.for_tenant(actor).filter(pk=person_id).exists():
        raise InvalidData("Unknown person.")
    corporations = Corporation.objects.for_tenant(actor)
    if corporation_id is not None and not corporations.filter(pk=corporation_id).exists():
        raise InvalidData("Unknown corporation.")


def _refresh_counters(
    *, person_ids: Iterable[int | None], corporation_ids: Iterable[int | None]
) -> None:
    """Recompute the deal counters of the given people/corporations from the alive
    deals. Recomputed instead of incremented so the counters can't drift."""
    for model, field, raw in (
        (Person, "person_id", person_ids),
        (Corporation, "corporation_id", corporation_ids),
    ):
        ids = {i for i in raw if i is not None}
        rows = (
            Deal.objects.filter(**{f"{field}__in": ids})
            .order_by()
            .values(field)
            .annotate(
                open=Count("pk", filter=Q(status=DealStatus.OPEN)),
                won=Count("pk", filter=Q(status=DealStatus.WON)),
                lost=Count("pk", filter=Q(status=DealStatus.LOST)),
            )
        )
        by_id = {r[field]: r for r in rows}
        for pk in ids:
            r = by_id.get(pk, {"open": 0, "won": 0, "lost": 0})
            model.all_objects.filter(pk=pk).update(
                open_deals_count=r["open"],
                won_deals_count=r["won"],
                lost_deals_count=r["lost"],
                closed_deals_count=r["won"] + r["lost"],
            )


def _pushed(deal: Deal) -> None:
    """Tell the company's open funnels the deal changed (they refetch)."""
    notify(deal.company_id, "deal", deal_id=deal.pk)


def _refresh_for(deal: Deal) -> None:
    _refresh_counters(person_ids=[deal.person_id], corporation_ids=[deal.corporation_id])


def _queryset(actor: Membership) -> QuerySet[Deal]:
    # The earliest pending activity (all-day first on a day), live from the activities so
    # it is right after any create/update; the kanban card needs the all-day distinction.
    pending = Activity.objects.filter(deal=OuterRef("pk"), done=False).order_by(
        "due_date", F("due_time").asc(nulls_first=True)
    )
    return (
        Deal.objects.for_tenant(actor)
        .annotate(
            next_activity_date=Subquery(pending.values("due_date")[:1]),
            next_activity_time=Subquery(pending.values("due_time")[:1]),
        )
        .select_related("owner", "pipeline", "stage", "person", "corporation")
        .prefetch_related("tags")
    )


def list_deals(
    actor: Membership,
    *,
    filters: Q | None = None,
    conditions: Mapping[str, Any] | None = None,
) -> QuerySet[Deal]:
    qs = _queryset(actor)
    if conditions is not None:
        qs = qs.filter(conditions_q(actor, conditions))
    return qs.filter(filters) if filters is not None else qs


def summarize_deals(
    actor: Membership,
    *,
    filters: Q | None = None,
    conditions: Mapping[str, Any] | None = None,
) -> list[Mapping[str, Any]]:
    """Deal count and total value per stage, for the kanban column headers."""
    # Filter first, then aggregate over distinct deals: a tag filter joins tags and
    # would otherwise count a deal once per matching row.
    matching = list_deals(actor, filters=filters, conditions=conditions).values("pk")
    return list(
        Deal.objects.for_tenant(actor)
        .filter(pk__in=matching)
        .values("stage_id")
        .annotate(count=Count("pk"), total_value=Sum("value"))
        .order_by("stage_id")
    )


def get_deal(actor: Membership, deal_id: int) -> Deal:
    deal = _queryset(actor).filter(pk=deal_id).first()
    if deal is None:
        raise NotFound("Deal not found.")
    return deal


def stage_history(actor: Membership, deal_id: int) -> QuerySet[Any]:
    """Each stage the deal entered, oldest first (from its pghistory stage events)."""
    deal = get_deal(actor, deal_id)
    # pghistory builds the event model at runtime, so it's looked up rather than imported.
    events = apps.get_model("deals", "DealStageEvent").objects
    return events.filter(pgh_obj=deal).order_by("pgh_created_at", "pgh_id")


@transaction.atomic
def create_deal(
    *,
    actor: Membership,
    name: str,
    pipeline_id: int,
    stage_id: int,
    value: Decimal = Decimal("0"),
    currency: str = Currency.BRL,
    person_id: int | None = None,
    corporation_id: int | None = None,
    owner_id: int | None = None,
    tag_ids: Iterable[int] = (),
    custom_fields: Mapping[str, Any] | None = None,
) -> Deal:
    name = _clean_name(name)
    _check_value(value)
    _check_currency(currency)
    _check_pipeline_and_stage(actor, pipeline_id, stage_id)
    _check_links(actor, person_id, corporation_id)
    owner_id = owner_id if owner_id is not None else actor.user_id
    _check_owner(actor, owner_id)
    tags = _check_tags(actor, tag_ids)
    values = clean_values(actor, FieldEntity.DEAL, custom_fields or {})
    with pghistory.context(user=actor.user_id):
        deal = Deal.objects.create(
            company=actor.company,
            name=name,
            value=value,
            currency=currency,
            pipeline_id=pipeline_id,
            stage_id=stage_id,
            person_id=person_id,
            corporation_id=corporation_id,
            owner_id=owner_id,
            custom_fields=values,
            stage_changed_at=timezone.now(),
        )
    deal.tags.set(tags)
    _check_required_fields(deal)
    _refresh_for(deal)
    _pushed(deal)
    return get_deal(actor, deal.pk)


# A reason with one of these names (any case) asks for a typed detail.
OTHER_LOST_REASONS = frozenset({"outro", "outros"})
OTHER_FIXED = "The Other reason cannot be renamed or deleted."


def _sentence(text: str) -> str:
    """One spacing and casing for typed reasons, so "NÃO quis comprar" and "não  quis comprar"
    are the same reason: single spaces, first letter upper case, the rest lower case."""
    text = " ".join(text.split()).lower()
    return text[:1].upper() + text[1:]


def _apply_status(
    deal: Deal,
    status: str,
    lost_reason: str | None,
    lost_note: str | None,
    lost_reason_detail: str | None = None,
) -> None:
    if status not in DealStatus.values:
        raise InvalidData("Invalid status.")
    if lost_reason is not None and status != DealStatus.LOST:
        raise InvalidData("lost_reason is only allowed for lost deals.")
    if lost_note is not None and status != DealStatus.LOST:
        raise InvalidData("lost_note is only allowed for lost deals.")
    if lost_reason_detail is not None and status != DealStatus.LOST:
        raise InvalidData("lost_reason_detail is only allowed for lost deals.")
    if status != deal.status:
        now = timezone.now()
        deal.status = DealStatus(status)
        deal.won_at = now if status == DealStatus.WON else None
        deal.lost_at = now if status == DealStatus.LOST else None
        deal.closed_at = None if status == DealStatus.OPEN else now
        deal.lost_reason = ""
        deal.lost_reason_detail = ""
        deal.lost_note = ""
    if lost_reason is not None:
        deal.lost_reason = lost_reason.strip()
    if lost_note is not None:
        deal.lost_note = lost_note.strip()
    if lost_reason is not None or lost_reason_detail is not None:
        _apply_detail(deal, lost_reason_detail)


def _apply_detail(deal: Deal, detail: str | None) -> None:
    """Reason "Outro" needs the typed detail; others have none (a stale one is dropped)."""
    if deal.lost_reason.casefold() not in OTHER_LOST_REASONS:
        if detail:
            raise InvalidData("lost_reason_detail is only allowed when the reason is Other.")
        deal.lost_reason_detail = ""
        return
    if detail is not None:
        deal.lost_reason_detail = _sentence(detail)
    if not deal.lost_reason_detail:
        raise InvalidData("Describe the reason when it is Other.")


@transaction.atomic
def update_deal(*, actor: Membership, deal_id: int, **fields: Any) -> Deal:
    unknown = sorted(set(fields) - DEAL_FIELDS)
    if unknown:
        raise InvalidData(f"Unknown or read-only deal fields: {', '.join(unknown)}.")
    deal = get_deal(actor, deal_id)
    old_person_id, old_corporation_id = deal.person_id, deal.corporation_id
    old_owner_id = deal.owner_id
    if "name" in fields:
        deal.name = _clean_name(fields["name"])
    if "value" in fields:
        deal.value = _check_value(fields["value"])
    if "currency" in fields:
        deal.currency = _check_currency(fields["currency"])
    old_stage_id = deal.stage_id
    deal.pipeline_id = fields.get("pipeline_id", deal.pipeline_id)
    deal.stage_id = fields.get("stage_id", deal.stage_id)
    if {"pipeline_id", "stage_id"} & fields.keys():
        _check_pipeline_and_stage(actor, deal.pipeline_id, deal.stage_id)
        if deal.stage_id != old_stage_id:
            deal.stage_changed_at = timezone.now()
    deal.person_id = fields.get("person_id", deal.person_id)
    deal.corporation_id = fields.get("corporation_id", deal.corporation_id)
    if {"person_id", "corporation_id"} & fields.keys():
        _check_links(actor, deal.person_id, deal.corporation_id)
    if "owner_id" in fields:
        _check_owner(actor, fields["owner_id"])
        deal.owner_id = fields["owner_id"]
    tags = _check_tags(actor, fields["tag_ids"]) if "tag_ids" in fields else None
    if "custom_fields" in fields:
        deal.custom_fields = clean_values(
            actor, FieldEntity.DEAL, fields["custom_fields"], current=deal.custom_fields
        )
    _apply_status(
        deal,
        fields.get("status", deal.status),
        fields.get("lost_reason"),
        fields.get("lost_note"),
        fields.get("lost_reason_detail"),
    )
    with pghistory.context(user=actor.user_id):
        deal.save()
    if tags is not None:
        deal.tags.set(tags)
    if deal.stage_id != old_stage_id:
        _check_required_fields(deal)
    _refresh_counters(
        person_ids=[old_person_id, deal.person_id],
        corporation_ids=[old_corporation_id, deal.corporation_id],
    )
    follow_deal_links(deal, old_person_id=old_person_id, old_corporation_id=old_corporation_id)
    if deal.owner_id not in (None, old_owner_id):
        _contacts_follow_owner(deal)
    _pushed(deal)
    return get_deal(actor, deal.pk)


def _contacts_follow_owner(deal: Deal) -> None:
    """A deal handed to someone else takes its person and corporation along.
    Always on for now; a company setting to turn it off comes later."""
    now = timezone.now()
    for model, pk in ((Person, deal.person_id), (Corporation, deal.corporation_id)):
        if pk is not None:
            # The owner was checked as an active member of this company by `update_deal`.
            model.all_objects.filter(pk=pk).update(owner_id=deal.owner_id, updated_at=now)


def delete_deal(*, actor: Membership, deal_id: int) -> None:
    soft_delete_deal(get_deal(actor, deal_id))


@transaction.atomic
def soft_delete_deal(deal: Deal) -> None:
    """Staff-level (no actor): used by the API and the admin."""
    deal.soft_delete()
    _refresh_for(deal)
    _pushed(deal)


@transaction.atomic
def restore_deal(deal: Deal) -> None:
    """Staff-level: bring a deleted deal back if what it points to is alive."""
    pipeline_alive = Pipeline.objects.filter(pk=deal.pipeline_id).exists()
    if not pipeline_alive or not Stage.objects.filter(pk=deal.stage_id).exists():
        raise Conflict("Restore the pipeline and stage first.")
    person_alive = deal.person_id and Person.objects.filter(pk=deal.person_id).exists()
    corp_alive = deal.corporation_id and Corporation.objects.filter(pk=deal.corporation_id).exists()
    if not person_alive and not corp_alive:
        raise Conflict("Restore the person or corporation first.")
    deal.restore()
    _refresh_for(deal)
    _pushed(deal)


def list_lost_reasons(actor: Membership) -> QuerySet[LostReason]:
    """The "Outro" reason always comes last, whatever its position."""
    is_other = Case(
        When(name__iregex=r"^(" + "|".join(sorted(OTHER_LOST_REASONS)) + ")$", then=Value(True)),
        default=Value(False),
        output_field=BooleanField(),
    )
    return (
        LostReason.objects.for_tenant(actor)
        .annotate(is_other=is_other)
        .order_by("is_other", "position", "pk")
    )


def _require_reason_manager(actor: Membership) -> None:
    if not actor.can_manage:
        raise NotAllowed("Only owners and admins can manage lost reasons.")


def _lock_company(company_id: Any) -> None:
    """Serialize lost reason writes within a company."""
    Company.objects.select_for_update().get(pk=company_id)


def _reason_name(actor: Membership, name: str, *, exclude_id: int | None = None) -> str:
    name = _sentence(name)
    if not name:
        raise InvalidData("The name cannot be blank.")
    if name.casefold() in OTHER_LOST_REASONS:
        raise InvalidData("Outro is reserved.")
    taken = LostReason.objects.for_tenant(actor).filter(name__iexact=name)
    if exclude_id is not None:
        taken = taken.exclude(pk=exclude_id)
    if taken.exists():
        raise Conflict("There is already a lost reason with this name.")
    return name


def _renumber_reasons(reasons: Iterable[LostReason]) -> None:
    reasons = list(reasons)
    for position, reason in enumerate(reasons):
        reason.position = position
    LostReason.objects.bulk_update(reasons, ["position"])


@transaction.atomic
def create_lost_reason(*, actor: Membership, name: str) -> LostReason:
    _require_reason_manager(actor)
    _lock_company(actor.company_id)
    name = _reason_name(actor, name)
    # "Outro" lists last whatever its position, so the end of the line is fine.
    position = LostReason.objects.for_tenant(actor).count()
    return LostReason.objects.create(
        company_id=actor.company_id, owner=actor.user, name=name, position=position
    )


@transaction.atomic
def update_lost_reason(*, actor: Membership, reason_id: int, name: str) -> LostReason:
    """Rename, and rewrite the text of the company's deals lost with the old name."""
    _require_reason_manager(actor)
    _lock_company(actor.company_id)
    reason = get_for_tenant(LostReason, actor, reason_id)
    if reason.name.casefold() in OTHER_LOST_REASONS:
        raise InvalidData(OTHER_FIXED)
    new_name = _reason_name(actor, name, exclude_id=reason.pk)
    old_name = reason.name
    if new_name != old_name:
        reason.name = new_name
        reason.save(update_fields=["name", "updated_at"])
        Deal.all_objects.filter(company_id=actor.company_id, lost_reason=old_name).update(
            lost_reason=new_name
        )
    return reason


@transaction.atomic
def reorder_lost_reasons(*, actor: Membership, reason_ids: Sequence[int]) -> list[LostReason]:
    _require_reason_manager(actor)
    _lock_company(actor.company_id)
    reasons = {r.pk: r for r in LostReason.objects.for_tenant(actor)}
    if len(reason_ids) != len(set(reason_ids)) or set(reason_ids) != set(reasons):
        raise InvalidData("reason_ids must list every lost reason exactly once.")
    _renumber_reasons(reasons[pk] for pk in reason_ids)
    return list(list_lost_reasons(actor))


@transaction.atomic
def delete_lost_reason(*, actor: Membership, reason_id: int) -> None:
    """Soft delete; deals keep their text."""
    _require_reason_manager(actor)
    _lock_company(actor.company_id)
    reason = get_for_tenant(LostReason, actor, reason_id)
    if reason.name.casefold() in OTHER_LOST_REASONS:
        raise InvalidData(OTHER_FIXED)
    reason.soft_delete()
    _renumber_reasons(LostReason.objects.for_tenant(actor))


def create_default_lost_reasons(company: Company) -> list[LostReason]:
    """Staff-level (no actor): seed a new company's lost reasons."""
    return [
        LostReason.objects.create(company=company, name=name, position=position)
        for position, name in enumerate(DEFAULT_LOST_REASONS)
    ]


def select_deals(
    actor: Membership,
    *,
    ids: Iterable[int] | None = None,
    pipeline_id: int | None = None,
    conditions: Mapping[str, Any] | None = None,
    exclude_ids: Iterable[int] = (),
) -> QuerySet[Deal]:
    """The deals a bulk action targets: explicit `ids` (all must be live deals of the
    company, else NotFound) or everything matching the list filters minus `exclude_ids`."""
    if ids is not None:
        wanted = set(ids)
        qs = list_deals(actor).filter(pk__in=wanted)
        if wanted - set(qs.values_list("pk", flat=True)):
            raise NotFound("Deal not found.")
        return qs
    filters = Q(pipeline_id=pipeline_id) if pipeline_id is not None else None
    return list_deals(actor, filters=filters, conditions=conditions).exclude(pk__in=exclude_ids)


def _bulk_pks(deals: QuerySet[Deal]) -> list[int]:
    pks = list(dict.fromkeys(deals.order_by("pk").values_list("pk", flat=True)[: MAX_BULK + 1]))
    if len(pks) > MAX_BULK:
        raise InvalidData(f"Too many deals at once (max {MAX_BULK}).")
    return pks


def _tag_ids(actor: Membership, deal_id: int, change: Mapping[str, Any]) -> list[int]:
    ids = set(change["ids"])
    current = {t.pk for t in get_deal(actor, deal_id).tags.all()}
    return sorted({"add": current | ids, "remove": current - ids, "replace": ids}[change["mode"]])


# shortcut: one update_deal per deal (N queries each); batch it if bulk edits get slow.
@transaction.atomic
def bulk_update_deals(
    *, actor: Membership, deals: QuerySet[Deal], changes: Mapping[str, Any]
) -> int:
    """All or nothing: the first deal that fails undoes the rest."""
    pks = _bulk_pks(deals)
    fields = {k: v for k, v in changes.items() if k != "tags"}
    for pk in pks:
        tags = changes.get("tags")
        extra = {"tag_ids": _tag_ids(actor, pk, tags)} if tags is not None else {}
        update_deal(actor=actor, deal_id=pk, **fields, **extra)
    return len(pks)


@transaction.atomic
def bulk_delete_deals(*, actor: Membership, deals: QuerySet[Deal]) -> int:
    pks = _bulk_pks(deals)
    for pk in pks:
        delete_deal(actor=actor, deal_id=pk)
    return len(pks)
