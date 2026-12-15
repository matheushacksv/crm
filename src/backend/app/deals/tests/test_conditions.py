from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from app.common.exceptions import InvalidData
from app.companies.models import Company, Role
from app.corporations import services as corp_services
from app.deals import services
from app.deals.conditions import conditions_q
from app.deals.models import Deal
from app.people import services as people_services
from app.pipelines import services as pipeline_services
from app.tags import services as tag_services
from app.tags.models import TagEntity

pytestmark = pytest.mark.django_db

SP = ZoneInfo("America/Sao_Paulo")


def at(*args) -> datetime:
    return datetime(*args, tzinfo=SP)


def c(entity, field, operator, value=None):
    return {"entity": entity, "field": field, "operator": operator, "value": value}


def d(field, operator, value=None):
    return c("deal", field, operator, value)


def p(field, operator, value=None):
    return c("person", field, operator, value)


def co(field, operator, value=None):
    return c("corporation", field, operator, value)


@pytest.fixture
def world(team):
    """Three deals: Alpha (person Ann), Beta (corporation Acme), Gamma (person Bob)."""
    actor = team["owner"]
    pipeline = pipeline_services.create_pipeline(actor=actor, name="Sales", stages=["New", "Won"])
    new, won = pipeline.stages.all()
    ptag = tag_services.create_tag(actor=actor, name="VIP", entity=TagEntity.PERSON)
    ctag = tag_services.create_tag(actor=actor, name="Big", entity=TagEntity.CORPORATION)
    hot = tag_services.create_tag(actor=actor, name="Hot", entity=TagEntity.DEAL)
    cold = tag_services.create_tag(actor=actor, name="Cold", entity=TagEntity.DEAL)
    ann = people_services.create_person(
        actor=actor,
        name="Ann Lee",
        cpf="123.456.789-09",
        owner_id=team["admin"].user_id,
        tag_ids=[ptag.pk],
        emails=[{"email": "ann@x.com"}, {"email": "ann@work.com"}],
        phones=[{"number": "+5511987654321"}, {"number": "+5511912345678"}],
    )
    bob = people_services.create_person(actor=actor, name="Bob")
    acme = corp_services.create_corporation(
        actor=actor,
        name="Acme SA",
        cnpj="11.222.333/0001-81",
        segment="Tech",
        city="Rio",
        state="RJ",
        owner_id=team["member"].user_id,
        tag_ids=[ctag.pk],
        emails=[{"email": "hi@acme.com"}],
        phones=[{"number": "+552130001000"}],
    )
    alpha = services.create_deal(
        actor=actor,
        name="Alpha",
        value=100,
        pipeline_id=pipeline.pk,
        stage_id=new.pk,
        person_id=ann.pk,
        tag_ids=[hot.pk, cold.pk],
    )
    beta = services.create_deal(
        actor=actor,
        name="Beta",
        value=200,
        pipeline_id=pipeline.pk,
        stage_id=won.pk,
        corporation_id=acme.pk,
        owner_id=team["admin"].user_id,
    )
    gamma = services.create_deal(
        actor=actor,
        name="Gamma",
        value=300,
        pipeline_id=pipeline.pk,
        stage_id=new.pk,
        person_id=bob.pk,
        owner_id=team["member"].user_id,
        tag_ids=[hot.pk],
    )
    Deal.objects.filter(pk=alpha.pk).update(
        created_at=at(2026, 3, 10, 12),
        next_activity_at=at(2026, 3, 12, 11),
        lost_reason="Preço alto",
    )
    Deal.objects.filter(pk=beta.pk).update(
        created_at=at(2026, 3, 11, 0, 0), next_activity_at=at(2026, 3, 13, 15), status="won"
    )
    Deal.objects.filter(pk=gamma.pk).update(
        created_at=at(2026, 3, 11, 23, 59, 59), next_activity_at=at(2026, 3, 14, 1)
    )
    return {
        "stages": (new, won),
        "tags": (hot, cold),
        "users": {k: team[k].user_id for k in ("owner", "admin", "member")},
    }


def run(actor, all_=(), any_=()) -> set[str]:
    q = conditions_q(actor, {"all": list(all_), "any": list(any_)})
    return set(Deal.objects.for_tenant(actor).filter(q).values_list("name", flat=True))


ALPHA, BETA, GAMMA = {"Alpha"}, {"Beta"}, {"Gamma"}
EVERY = ALPHA | BETA | GAMMA


@pytest.mark.parametrize(
    ("cond", "expected"),
    [
        (d("name", "is", "ALPHA"), ALPHA),
        (d("name", "is_not", "alpha"), BETA | GAMMA),
        (d("name", "contains", "mm"), GAMMA),
        (d("name", "not_contains", "a"), set()),
        (d("lost_reason", "is_empty"), BETA | GAMMA),
        (d("lost_reason", "is_not_empty"), ALPHA),
        (p("name", "contains", "ann"), ALPHA),
        (p("name", "is_empty"), BETA),
        (p("name", "is_not_empty"), ALPHA | GAMMA),
        (p("email", "is", "ANN@x.com"), ALPHA),
        (p("email", "contains", "ann@"), ALPHA),
        (p("email", "is_not", "ann@x.com"), BETA | GAMMA),
        (p("email", "is_empty"), BETA | GAMMA),
        (p("email", "is_not_empty"), ALPHA),
        (p("phone", "contains", "987654321"), ALPHA),
        (co("name", "is", "acme sa"), BETA),
        (co("segment", "is", "tech"), BETA),
        (co("city", "not_contains", "rio"), ALPHA | GAMMA),
        (co("email", "contains", "acme"), BETA),
        (co("phone", "is_not_empty"), BETA),
        (co("phone", "is_empty"), ALPHA | GAMMA),
        # documents
        (p("cpf", "is", "123.456.789-09"), ALPHA),
        (p("cpf", "is", "12345678909"), ALPHA),
        (p("cpf", "is_not", "123.456.789-09"), BETA | GAMMA),
        (p("cpf", "contains", "456.789"), ALPHA),
        (p("cpf", "is_empty"), BETA | GAMMA),
        (p("cpf", "is_not_empty"), ALPHA),
        (co("cnpj", "is", "11.222.333/0001-81"), BETA),
        (co("cnpj", "contains", "222.333"), BETA),
        (co("cnpj", "is_empty"), ALPHA | GAMMA),
        (co("cnpj", "is_not_empty"), BETA),
        # numbers
        (d("value", "eq", 200), BETA),
        (d("value", "ne", "200"), ALPHA | GAMMA),
        (d("value", "gt", 100), BETA | GAMMA),
        (d("value", "gte", 200.0), BETA | GAMMA),
        (d("value", "lt", 200), ALPHA),
        (d("value", "lte", "200"), ALPHA | BETA),
        # choices
        (d("status", "is", "won"), BETA),
        (d("status", "is_not", "won"), ALPHA | GAMMA),
        (d("status", "is_any_of", ["won", "lost"]), BETA),
        (co("state", "is", "RJ"), BETA),
        (co("state", "is_any_of", ["SP", "RJ"]), BETA),
        (co("state", "is_not", "RJ"), ALPHA | GAMMA),
        # people tags / owner
        (p("tags", "is_not_empty"), ALPHA),
        (co("tags", "is_empty"), ALPHA | GAMMA),
        (co("tags", "is_not_empty"), BETA),
        (p("owner", "is_not_empty"), ALPHA | GAMMA),
        (co("owner", "is_empty"), ALPHA | GAMMA),
        # dates: person/corporation created_at is "now", so every linked deal matches
        (p("created_at", "is_not_empty"), ALPHA | GAMMA),
        (co("created_at", "is_empty"), ALPHA | GAMMA),
        (d("won_at", "is_empty"), EVERY),
        (d("next_activity_at", "is_not_empty"), EVERY),
    ],
)
def test_single_conditions(team, world, cond, expected):
    assert run(team["owner"], [cond]) == expected


def test_choice_stage_member_and_tag_operators(team, world):
    actor = team["owner"]
    new, won = world["stages"]
    hot, cold = world["tags"]
    users = world["users"]
    assert run(actor, [d("stage", "is", won.pk)]) == BETA
    assert run(actor, [d("stage", "is_not", won.pk)]) == ALPHA | GAMMA
    assert run(actor, [d("stage", "is_any_of", [won.pk, new.pk])]) == EVERY
    assert run(actor, [d("owner", "is", users["admin"])]) == BETA
    assert run(actor, [d("owner", "is_not", users["admin"])]) == ALPHA | GAMMA
    assert run(actor, [d("owner", "is_any_of", [users["admin"], users["member"]])]) == BETA | GAMMA
    assert run(actor, [d("owner", "is", "me")]) == ALPHA
    assert run(actor, [d("owner", "is_any_of", ["me", users["member"]])]) == ALPHA | GAMMA
    assert run(team["admin"], [d("owner", "is", "me")]) == BETA
    Deal.objects.filter(name="Gamma").update(owner=None)
    assert run(actor, [d("owner", "is_empty")]) == GAMMA
    assert run(actor, [d("owner", "is_not_empty")]) == ALPHA | BETA
    assert run(actor, [d("tags", "has", hot.pk)]) == ALPHA | GAMMA
    assert run(actor, [d("tags", "not_has", cold.pk)]) == BETA | GAMMA
    assert run(actor, [d("tags", "has_any_of", [hot.pk, cold.pk])]) == ALPHA | GAMMA
    assert run(actor, [d("tags", "is_empty")]) == BETA
    assert run(actor, [d("tags", "is_not_empty")]) == ALPHA | GAMMA
    assert run(actor, [p("owner", "is", users["admin"])]) == ALPHA
    assert run(actor, [co("owner", "is", users["member"])]) == BETA


@pytest.mark.parametrize(
    ("cond", "expected"),
    [
        (d("created_at", "on", "2026-03-11"), BETA | GAMMA),
        (d("created_at", "on", "2026-03-10"), ALPHA),
        (d("created_at", "before", "2026-03-11"), ALPHA),
        (d("created_at", "after", "2026-03-10"), BETA | GAMMA),
        (d("created_at", "after", "2026-03-11"), set()),
        (d("created_at", "on", "today"), set()),
        (d("created_at", "before", "today"), EVERY),
        (d("created_at", "last_days", 1), set()),
        (d("created_at", "last_days", 2), BETA | GAMMA),
        (d("created_at", "last_days", 3), EVERY),
        (d("next_activity_at", "next_days", 1), ALPHA),
        (d("next_activity_at", "next_days", 2), ALPHA | BETA),
        (d("next_activity_at", "next_days", 3), EVERY),
        (d("closed_at", "is_empty"), EVERY),
    ],
)
def test_dates(team, world, monkeypatch, cond, expected):
    # "Now" is 2026-03-12 10:00 in São Paulo.
    monkeypatch.setattr(timezone, "now", lambda: at(2026, 3, 12, 10))
    assert run(team["owner"], [cond]) == expected


def test_all_and_any(team, world):
    actor = team["owner"]
    assert run(actor) == EVERY
    assert conditions_q(actor, {}) is not None
    assert run(actor, [d("value", "gte", 200), d("name", "contains", "a")]) == BETA | GAMMA
    assert run(actor, any_=[d("name", "is", "Alpha"), d("name", "is", "Beta")]) == ALPHA | BETA
    both = run(
        actor,
        [d("value", "gte", 200)],
        [d("name", "is", "Alpha"), d("name", "is", "Beta")],
    )
    assert both == BETA


def test_multi_valued_matches_do_not_duplicate_rows(team, world):
    actor = team["owner"]
    hot, cold = world["tags"]
    q = conditions_q(
        actor,
        {
            "all": [
                d("tags", "has_any_of", [hot.pk, cold.pk]),
                p("email", "contains", "ann"),
                p("phone", "contains", "+5511"),
            ]
        },
    )
    names = list(Deal.objects.for_tenant(actor).filter(q).values_list("name", flat=True))
    assert names == ["Alpha"]


def test_each_multi_valued_condition_is_independent(team, world):
    # Two different e-mails of the same person: both must be found on the same deal.
    both = [p("email", "is", "ann@x.com"), p("email", "is", "ann@work.com")]
    assert run(team["owner"], both) == ALPHA


def test_other_tenants_deals_never_match(team, world, make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    eve = make_membership(make_user("eve@example.com"), globex, Role.OWNER)
    pipeline = pipeline_services.create_pipeline(actor=eve, name="P", stages=["S"])
    person = people_services.create_person(actor=eve, name="Ann Lee", cpf="529.982.247-25")
    services.create_deal(
        actor=eve,
        name="Secret",
        pipeline_id=pipeline.pk,
        stage_id=pipeline.stages.first().pk,
        person_id=person.pk,
    )
    assert run(team["owner"], [p("name", "contains", "ann")]) == ALPHA
    assert run(eve, [p("name", "contains", "ann")]) == {"Secret"}
    assert run(team["owner"], [p("cpf", "is", "52998224725")]) == set()


@pytest.mark.parametrize(
    ("cond", "message"),
    [
        (c("deal", "foo", "is", 1), "Unknown field 'deal.foo'."),
        (c("person", "cnpj", "is", "1"), "Unknown field 'person.cnpj'."),
        (c("bogus", "name", "is", "x"), "Unknown field 'bogus.name'."),
        (d("name", "gt", 1), "Operator 'gt' doesn't apply to deal.name."),
        (d("value", "contains", 1), "Operator 'contains' doesn't apply to deal.value."),
        (p("cpf", "not_contains", "1"), "Operator 'not_contains' doesn't apply to person.cpf."),
        (d("name", "is", ""), "Invalid value for deal.name"),
        (d("name", "is", 5), "Invalid value for deal.name"),
        (d("name", "is"), "Invalid value for deal.name"),
        (p("cpf", "contains", "abc"), "Invalid value for person.cpf"),
        (d("value", "gt", "abc"), "Invalid value for deal.value"),
        (d("value", "gt", True), "Invalid value for deal.value"),
        (d("value", "gt", "NaN"), "Invalid value for deal.value"),
        (d("value", "gt", None), "Invalid value for deal.value"),
        (d("status", "is", "bogus"), "Invalid value for deal.status"),
        (d("status", "is", ["won"]), "Invalid value for deal.status"),
        (d("status", "is_any_of", "won"), "Invalid value for deal.status"),
        (d("status", "is_any_of", []), "Invalid value for deal.status"),
        (d("status", "is_any_of", ["won", "x"]), "Invalid value for deal.status"),
        (d("stage", "is", "1"), "Invalid value for deal.stage"),
        (d("stage", "is", True), "Invalid value for deal.stage"),
        (d("owner", "is", "you"), "Invalid value for deal.owner"),
        (d("tags", "has", "x"), "Invalid value for deal.tags"),
        (d("created_at", "on", "03/11/2026"), "Invalid value for deal.created_at"),
        (d("created_at", "on", 5), "Invalid value for deal.created_at"),
        (d("created_at", "last_days", 0), "Invalid value for deal.created_at"),
        (d("created_at", "next_days", "3"), "Invalid value for deal.created_at"),
    ],
)
def test_invalid_conditions(team, cond, message):
    with pytest.raises(InvalidData) as exc:
        conditions_q(team["owner"], {"all": [cond]})
    assert message in str(exc.value.detail)


def test_invalid_condition_inside_any_and_block_limit(team):
    with pytest.raises(InvalidData):
        conditions_q(team["owner"], {"any": [d("foo", "is", 1)]})
    with pytest.raises(InvalidData, match="At most 20"):
        conditions_q(team["owner"], {"all": [d("name", "is", "x")] * 21})
