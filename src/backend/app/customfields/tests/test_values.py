import pytest

from app.common.exceptions import InvalidData
from app.companies.models import Company, Role
from app.corporations import services as corp_services
from app.customfields import services
from app.customfields.models import FieldOption
from app.deals import services as deal_services
from app.people import services as people_services
from app.pipelines import services as pipeline_services

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(team):
    return team["owner"]


@pytest.fixture
def outsider(make_user, make_membership):
    return make_membership(
        make_user("out@example.com"), Company.objects.create(name="Globex"), Role.OWNER
    )


def field(actor, name, field_type="text", entity="person", **extra):
    return services.create_field(
        actor=actor, entity=entity, name=name, field_type=field_type, **extra
    )


def clean(actor, values, entity="person", current=None):
    return services.clean_values(actor, entity, values, current=current)


VALID = [
    ("text", "  hello ", "hello"),
    ("long_text", "x" * 300, "x" * 300),
    ("number", 3, 3),
    ("number", 2.5, 2.5),
    ("number", "7", 7),
    ("number", "1.50", 1.5),
    ("money", 1500, "1500.00"),
    ("money", 10.5, "10.50"),
    ("money", "-3.456", "-3.46"),
    ("date", "2026-02-28", "2026-02-28"),
    ("boolean", True, True),
    ("boolean", False, False),
]
INVALID = [
    ("text", "x" * 256),
    ("text", 5),
    ("long_text", "x" * 10001),
    ("number", True),
    ("number", "abc"),
    ("number", "NaN"),
    ("number", [1]),
    ("money", "Infinity"),
    ("money", False),
    ("money", "1" * 40),
    ("date", "2026-02-30"),
    ("date", "20260228"),
    ("date", 20260228),
    ("boolean", "true"),
    ("boolean", 1),
]


@pytest.mark.parametrize(("field_type", "raw", "stored"), VALID)
def test_valid_values(owner, field_type, raw, stored):
    f = field(owner, "F", field_type)
    result = clean(owner, {f.key: raw})[f.key]
    assert result == stored
    assert type(result) is type(stored)


@pytest.mark.parametrize(("field_type", "raw"), INVALID)
def test_invalid_values_name_the_field(owner, field_type, raw):
    f = field(owner, "My field", field_type)
    with pytest.raises(InvalidData, match=r"Invalid value for My field\."):
        clean(owner, {f.key: raw})


@pytest.mark.parametrize("empty", [None, "", "   ", []])
def test_empty_removes_the_key(owner, empty):
    f = field(owner, "F")
    assert clean(owner, {f.key: empty}, current={f.key: "old", "other": 1}) == {"other": 1}
    assert clean(owner, {f.key: empty}) == {}


def test_merge_keeps_other_keys_and_does_not_mutate_current(owner):
    a, b = field(owner, "A"), field(owner, "B")
    current = {a.key: "1", b.key: "2"}
    assert clean(owner, {b.key: "3"}, current=current) == {a.key: "1", b.key: "3"}
    assert current == {a.key: "1", b.key: "2"}
    assert clean(owner, {}, current=current) == current
    assert clean(owner, {}) == {}


def test_unknown_key(owner):
    with pytest.raises(InvalidData, match=r"Unknown custom field: nope\."):
        clean(owner, {"nope": "x"})


def test_key_of_another_entity_is_unknown(owner):
    f = field(owner, "F", entity="deal")
    with pytest.raises(InvalidData, match="Unknown custom field"):
        clean(owner, {f.key: "x"}, entity="person")


def test_deleted_field_is_rejected_on_write_but_kept_when_stored(owner):
    keep, gone = field(owner, "Keep"), field(owner, "Gone")
    services.delete_field(actor=owner, field_id=gone.pk)
    with pytest.raises(InvalidData, match="Unknown custom field"):
        clean(owner, {gone.key: "x"})
    stored = {gone.key: "old"}
    assert clean(owner, {keep.key: "k"}, current=stored) == {gone.key: "old", keep.key: "k"}


def test_other_company_field_is_unknown(owner, outsider):
    f = field(outsider, "Theirs")
    with pytest.raises(InvalidData, match="Unknown custom field"):
        clean(owner, {f.key: "x"})


def test_single_option(owner):
    f = field(owner, "Pick", "single_option", options=["A", "B"])
    other = field(owner, "Other", "single_option", options=["Z"])
    a, z = FieldOption.objects.get(field=f, label="A"), FieldOption.objects.get(field=other)
    assert clean(owner, {f.key: a.pk}) == {f.key: a.pk}
    for bad in (z.pk, "x", True, 0, [a.pk]):
        with pytest.raises(InvalidData, match=r"Invalid value for Pick\."):
            clean(owner, {f.key: bad})


def test_deleted_option_is_rejected(owner):
    f = field(owner, "Pick", "single_option", options=["A", "B"])
    a = FieldOption.objects.get(field=f, label="A")
    services.set_options(f, [{"id": None, "label": "B"}])
    with pytest.raises(InvalidData, match=r"Invalid value for Pick\."):
        clean(owner, {f.key: a.pk})


def test_multiple_options(owner):
    f = field(owner, "Many", "multiple_options", options=["A", "B", "C"])
    other = field(owner, "Other", "multiple_options", options=["Z"])
    a, _b, c = (FieldOption.objects.get(field=f, label=x).pk for x in "ABC")
    z = FieldOption.objects.get(field=other).pk
    assert clean(owner, {f.key: [c, a, a]}) == {f.key: sorted([a, c])}
    for bad in ([a, z], a, ["x"], [True]):
        with pytest.raises(InvalidData, match=r"Invalid value for Many\."):
            clean(owner, {f.key: bad})


def test_user(team, owner, outsider, make_user):
    f = field(owner, "Who", "user")
    member = team["member"].user_id
    assert clean(owner, {f.key: member}) == {f.key: member}
    inactive = team["member2"].user
    inactive.is_active = False
    inactive.save()
    for bad in (outsider.user_id, inactive.pk, "x", True):
        with pytest.raises(InvalidData, match=r"Invalid value for Who\."):
            clean(owner, {f.key: bad})


# ---------- wired into the entities ----------


@pytest.fixture
def make_record(team):
    """entity -> callable(**kw) creating a record of it with Wagner Vinicius as the name."""
    owner = team["owner"]
    person = people_services.create_person(actor=owner, name="Wagner Vinicius")
    pipeline = pipeline_services.create_pipeline(actor=owner, name="Sales", stages=["New"])

    def deal(**kw):
        return deal_services.create_deal(
            actor=owner,
            name="Wagner Vinicius",
            pipeline_id=pipeline.pk,
            stage_id=pipeline.stages.first().pk,
            person_id=person.pk,
            **kw,
        )

    return {
        "person": lambda **kw: people_services.create_person(
            actor=owner, name="Wagner Vinicius", **kw
        ),
        "corporation": lambda **kw: corp_services.create_corporation(
            actor=owner, name="Wagner Vinicius", **kw
        ),
        "deal": deal,
    }


@pytest.fixture
def mutators(team):
    owner = team["owner"]
    return {
        "person": (
            lambda pk, **kw: people_services.update_person(actor=owner, person_id=pk, **kw),
            lambda qs, ch: people_services.bulk_update_people(actor=owner, people=qs, changes=ch),
            people_services.list_people,
        ),
        "corporation": (
            lambda pk, **kw: corp_services.update_corporation(actor=owner, corporation_id=pk, **kw),
            lambda qs, ch: corp_services.bulk_update_corporations(
                actor=owner, corporations=qs, changes=ch
            ),
            corp_services.list_corporations,
        ),
        "deal": (
            lambda pk, **kw: deal_services.update_deal(actor=owner, deal_id=pk, **kw),
            lambda qs, ch: deal_services.bulk_update_deals(actor=owner, deals=qs, changes=ch),
            deal_services.list_deals,
        ),
    }


@pytest.mark.parametrize("entity", ["person", "corporation", "deal"])
def test_entity_create_update_and_bulk(owner, make_record, mutators, entity):
    a = field(owner, "A", entity=entity)
    b = field(owner, "B", entity=entity)
    update, bulk, listing = mutators[entity]
    record = make_record[entity](custom_fields={a.key: "one"})
    assert record.custom_fields == {a.key: "one"}
    assert make_record[entity]().custom_fields == {}

    record = update(record.pk, custom_fields={b.key: "two"})
    assert record.custom_fields == {a.key: "one", b.key: "two"}
    record = update(record.pk, custom_fields={a.key: None})
    assert record.custom_fields == {b.key: "two"}

    assert bulk(listing(owner), {"custom_fields": {a.key: "bulk"}}) == listing(owner).count()
    assert {r.custom_fields[a.key] for r in listing(owner)} == {"bulk"}
    assert {"two"} <= {r.custom_fields.get(b.key) for r in listing(owner)}

    with pytest.raises(InvalidData, match="Unknown custom field"):
        make_record[entity](custom_fields={"nope": "x"})
    with pytest.raises(InvalidData, match="Unknown custom field"):
        update(record.pk, custom_fields={"nope": "x"})
    # all or nothing: a bad value rolls the whole bulk back
    with pytest.raises(InvalidData):
        bulk(listing(owner), {"custom_fields": {"nope": "x"}})
