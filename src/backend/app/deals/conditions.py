"""Condition language to filter deals (see `DealConditions` in schemas).

`conditions_q` validates a `{"all": [...], "any": [...]}` document and builds one `Q`
for `Deal`. Conditions on multi-valued relations (tags, e-mails, phones) become a
`pk__in` subquery so a deal never matches twice.
"""

import re
from collections.abc import Callable, Mapping
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, NamedTuple

from django.db.models import Q
from django.utils import timezone

from app.common.exceptions import InvalidData
from app.companies.models import Membership
from app.corporations.cnpj import clean_cnpj
from app.corporations.models import BrazilianState
from app.deals.models import Deal, DealStatus


class Field(NamedTuple):
    kind: str
    path: str  # ORM path relative to Deal
    choices: frozenset[str] = frozenset()
    multi: bool = False  # goes through a multi-valued relation


def _fields(prefix: str, **specs: Field) -> dict[str, Field]:
    return {name: f._replace(path=prefix + f.path) for name, f in specs.items()}


_DATES = ("created_at", "updated_at", "won_at", "lost_at", "closed_at")
_DEAL_DATES = (*_DATES, "stage_changed_at", "next_activity_at", "last_activity_at")
_STATES = frozenset(BrazilianState.values)

FIELDS: dict[str, dict[str, Field]] = {
    "deal": {
        "name": Field("text", "name"),
        "value": Field("number", "value"),
        "status": Field("choice", "status", frozenset(DealStatus.values)),
        "stage": Field("id", "stage_id"),
        "owner": Field("member", "owner_id"),
        "tags": Field("tag", "tags__id", multi=True),
        "lost_reason": Field("text", "lost_reason"),
        "lost_reason_detail": Field("text", "lost_reason_detail"),
        **{n: Field("date", n) for n in _DEAL_DATES},
    },
    "person": _fields(
        "person__",
        name=Field("text", "name"),
        cpf=Field("cpf", "cpf"),
        email=Field("text", "emails__email", multi=True),
        phone=Field("text", "phones__number", multi=True),
        owner=Field("member", "owner_id"),
        tags=Field("tag", "tags__id", multi=True),
        created_at=Field("date", "created_at"),
    ),
    "corporation": _fields(
        "corporation__",
        name=Field("text", "name"),
        cnpj=Field("cnpj", "cnpj"),
        segment=Field("text", "segment"),
        city=Field("text", "city"),
        state=Field("choice", "state", _STATES),
        email=Field("text", "emails__email", multi=True),
        phone=Field("text", "phones__number", multi=True),
        owner=Field("member", "owner_id"),
        tags=Field("tag", "tags__id", multi=True),
        created_at=Field("date", "created_at"),
    ),
}

MAX_BLOCK = 20


# --- value parsers: (raw, field, actor) -> parsed, or InvalidData -----------------


def _bad(field: str, why: str) -> InvalidData:
    return InvalidData(f"Invalid value for {field}: {why}.")


def _text(raw: Any, name: str, **_: Any) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise _bad(name, "expected a non-empty string")
    return raw.strip()


def _document(clean: Callable[[str], str]) -> Callable[..., str]:
    def parse(raw: Any, name: str, **_: Any) -> str:
        value = clean(_text(raw, name))
        if not value:
            raise _bad(name, "no digits or letters left to search")
        return value

    return parse


def _number(raw: Any, name: str, **_: Any) -> Decimal:
    try:
        if isinstance(raw, bool):
            raise TypeError
        value = Decimal(str(raw))
    except (InvalidOperation, TypeError):
        raise _bad(name, "expected a number") from None
    if not value.is_finite():
        raise _bad(name, "expected a finite number")
    return value


def _int(raw: Any, name: str, **_: Any) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise _bad(name, "expected an integer")
    return raw


def _choice(raw: Any, name: str, field: Field, **_: Any) -> str:
    if not isinstance(raw, str) or raw not in field.choices:
        raise _bad(name, f"expected one of {', '.join(sorted(field.choices))}")
    return str(raw)


def _member(raw: Any, name: str, actor: Membership, **_: Any) -> int:
    return actor.user_id if raw == "me" else _int(raw, name)


def _days(raw: Any, name: str, **_: Any) -> int:
    if _int(raw, name) < 1:
        raise _bad(name, "expected an integer of at least 1")
    return raw


def _day(raw: Any, name: str, **_: Any) -> date:
    if raw == "today":
        return _local_today()
    try:
        return date.fromisoformat(raw)
    except (TypeError, ValueError):
        raise _bad(name, "expected YYYY-MM-DD or 'today'") from None


def _many(one: Callable[..., Any]) -> Callable[..., list[Any]]:
    def parse(raw: Any, name: str, **kw: Any) -> list[Any]:
        if not isinstance(raw, list) or not raw:
            raise _bad(name, "expected a non-empty list")
        return [one(item, name, **kw) for item in raw]

    return parse


# --- dates -----------------------------------------------------------------------


def _local_today() -> date:
    return timezone.localtime(timezone.now(), timezone.get_default_timezone()).date()


def _start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=timezone.get_default_timezone())


def _on(p: str, d: date) -> Q:
    return Q(**{f"{p}__gte": _start(d), f"{p}__lt": _start(d + timedelta(days=1))})


def _last_days(p: str, n: int) -> Q:
    since = _start(_local_today() - timedelta(days=n - 1))
    return Q(**{f"{p}__gte": since, f"{p}__lte": timezone.now()})


def _next_days(p: str, n: int) -> Q:
    until = _start(_local_today() + timedelta(days=n))
    return Q(**{f"{p}__gte": timezone.now(), f"{p}__lt": until})


# --- operator tables: kind -> op -> (value parser | None, builder, negated) --------

Builder = Callable[[str, Any], Q]
Op = tuple[Callable[..., Any] | None, Builder, bool]


def _q(lookup: str) -> Builder:
    return lambda p, v: Q(**{f"{p}__{lookup}": v})


def _present(p: str, _: Any) -> Q:
    return Q(**{f"{p}__isnull": False})


def _not_blank(p: str, _: Any) -> Q:
    return Q(**{f"{p}__gt": ""})  # false for NULL and '' alike


def _equality(parse: Callable[..., Any]) -> dict[str, Op]:
    return {
        "is": (parse, _q("exact"), False),
        "is_not": (parse, _q("exact"), True),
        "is_any_of": (_many(parse), _q("in"), False),
    }


def _text_ops(parse: Callable[..., Any]) -> dict[str, Op]:
    return {
        "is": (parse, _q("iexact"), False),
        "is_not": (parse, _q("iexact"), True),
        "contains": (parse, _q("icontains"), False),
        "is_empty": (None, _not_blank, True),
        "is_not_empty": (None, _not_blank, False),
    }


_EMPTY_OPS: dict[str, Op] = {
    "is_empty": (None, _present, True),
    "is_not_empty": (None, _present, False),
}

KINDS: dict[str, dict[str, Op]] = {
    "text": {**_text_ops(_text), "not_contains": (_text, _q("icontains"), True)},
    "cpf": _text_ops(_document(lambda s: re.sub(r"\D", "", s))),
    "cnpj": _text_ops(_document(clean_cnpj)),
    "number": {
        op: (_number, _q(lookup), negated)
        for op, lookup, negated in (
            ("eq", "exact", False),
            ("ne", "exact", True),
            ("gt", "gt", False),
            ("gte", "gte", False),
            ("lt", "lt", False),
            ("lte", "lte", False),
        )
    },
    "choice": _equality(_choice),
    "id": _equality(_int),
    "member": {**_equality(_member), **_EMPTY_OPS},
    "tag": {
        "has": (_int, _q("exact"), False),
        "not_has": (_int, _q("exact"), True),
        "has_any_of": (_many(_int), _q("in"), False),
        **_EMPTY_OPS,
    },
    "date": {
        "on": (_day, _on, False),
        "before": (_day, lambda p, d: Q(**{f"{p}__lt": _start(d)}), False),
        "after": (
            _day,
            lambda p, d: Q(**{f"{p}__gte": _start(d + timedelta(days=1))}),
            False,
        ),
        "last_days": (_days, _last_days, False),
        "next_days": (_days, _next_days, False),
        **_EMPTY_OPS,
    },
}


def _condition_q(actor: Membership, cond: Mapping[str, Any]) -> Q:
    entity, name, op = cond["entity"], cond["field"], cond["operator"]
    field = FIELDS.get(entity, {}).get(name)
    if field is None:
        raise InvalidData(f"Unknown field '{entity}.{name}'.")
    spec = KINDS[field.kind].get(op)
    if spec is None:
        raise InvalidData(f"Operator '{op}' doesn't apply to {entity}.{name}.")
    parse, build, negated = spec
    value = None
    if parse:
        value = parse(cond.get("value"), f"{entity}.{name}", field=field, actor=actor)
    q = build(field.path, value)
    if field.multi:
        q = Q(pk__in=Deal.objects.for_tenant(actor).filter(q).values("pk"))
    return ~q if negated else q


def conditions_q(actor: Membership, conditions: Mapping[str, Any]) -> Q:
    """Q for `{"all": [...], "any": [...]}`: every `all` holds and, if `any` isn't
    empty, at least one `any` holds. Raises `InvalidData` on anything unknown."""
    all_of = conditions.get("all") or []
    any_of = conditions.get("any") or []
    if len(all_of) > MAX_BLOCK or len(any_of) > MAX_BLOCK:
        raise InvalidData(f"At most {MAX_BLOCK} conditions per block.")
    q = Q()
    for cond in all_of:
        q &= _condition_q(actor, cond)
    if any_of:
        any_q = Q()
        for cond in any_of:
            any_q |= _condition_q(actor, cond)
        q &= any_q
    return q
