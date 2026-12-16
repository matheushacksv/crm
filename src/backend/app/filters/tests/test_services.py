import pytest

from app.common.exceptions import InvalidData, NotAllowed, NotFound
from app.companies.models import Company, Role
from app.filters import services
from app.filters.models import FilterFavorite, FilterScope, SavedFilter, Visibility

pytestmark = pytest.mark.django_db

GOOD = {"all": [{"entity": "deal", "field": "name", "operator": "contains", "value": "x"}]}


def make(actor, name="F", visibility=Visibility.PRIVATE, conditions=GOOD):
    return services.create_filter(
        actor=actor, name=name, visibility=visibility, conditions=conditions
    )


@pytest.fixture
def globex_owner(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    return make_membership(make_user("globex@example.com"), globex, Role.OWNER)


def test_create_sets_owner_and_defaults(team):
    f = make(team["member"])
    assert f.owner_id == team["member"].user_id
    assert f.company_id == team["member"].company_id
    assert f.visibility == Visibility.PRIVATE
    assert f.conditions == GOOD


@pytest.mark.parametrize(
    "bad",
    [
        {"all": [{"entity": "deal", "field": "nope", "operator": "is", "value": 1}]},
        {"all": [{"entity": "deal", "field": "name", "operator": "nope", "value": 1}]},
    ],
)
def test_invalid_conditions_are_rejected(team, bad):
    with pytest.raises(InvalidData):
        make(team["owner"], conditions=bad)
    f = make(team["owner"])
    with pytest.raises(InvalidData):
        services.update_filter(actor=team["owner"], filter_id=f.pk, conditions=bad)


def test_scope_default_filter_and_fixed(team):
    actor = team["owner"]
    funnel = make(actor, "A")
    assert funnel.scope == FilterScope.FUNNEL
    listed = services.create_filter(actor=actor, name="B", scope=FilterScope.LIST, conditions=GOOD)
    assert listed.scope == FilterScope.LIST
    assert services.list_filters(actor, scope=FilterScope.LIST).get() == listed
    assert services.list_filters(actor, scope=FilterScope.FUNNEL).get() == funnel
    assert services.list_filters(actor).count() == 2
    assert services.get_filter(actor, listed.pk) == listed
    with pytest.raises(InvalidData):
        services.update_filter(actor=actor, filter_id=listed.pk, scope=FilterScope.FUNNEL)


def test_update_unknown_field(team):
    f = make(team["owner"])
    with pytest.raises(InvalidData):
        services.update_filter(actor=team["owner"], filter_id=f.pk, owner=None)


def test_update_changes_fields(team):
    f = make(team["member"])
    services.update_filter(
        actor=team["member"],
        filter_id=f.pk,
        name="New",
        visibility=Visibility.COMPANY,
        conditions={},
    )
    f.refresh_from_db()
    assert (f.name, f.visibility, f.conditions) == ("New", Visibility.COMPANY, {})


def test_visibility(team):
    mine = make(team["member"], "mine")
    secret = make(team["admin"], "secret")
    shared = make(team["admin"], "shared", Visibility.COMPANY)
    assert list(services.list_filters(team["member"])) == [mine, shared]
    assert list(services.list_filters(team["admin"])) == [secret, shared]
    assert services.get_filter(team["member"], shared.pk) == shared
    # even owners don't see someone else's private filter
    for actor in (team["member"], team["owner"]):
        with pytest.raises(NotFound):
            services.get_filter(actor, secret.pk)


def test_tenant_isolation(team, globex_owner):
    other = make(globex_owner, visibility=Visibility.COMPANY)
    assert not services.list_filters(team["owner"]).exists()
    with pytest.raises(NotFound):
        services.get_filter(team["owner"], other.pk)
    with pytest.raises(NotFound):
        services.delete_filter(actor=team["owner"], filter_id=other.pk)


ROLES = ["owner", "admin", "member"]


@pytest.mark.parametrize("op", ["update", "delete"])
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize(
    ("creator", "visibility"),
    [("self", "private"), ("self", "company"), ("other", "company")],
)
def test_change_permissions(team, op, role, creator, visibility):
    actor = team[role]
    # "other" creator: a member, or admin when the actor is the member (never the actor)
    maker = actor if creator == "self" else team["member2" if role == "member" else "member"]
    f = make(maker, visibility=visibility)
    allowed = creator == "self" or actor.can_manage
    call = (
        (lambda: services.update_filter(actor=actor, filter_id=f.pk, name="Z"))
        if op == "update"
        else (lambda: services.delete_filter(actor=actor, filter_id=f.pk))
    )
    if allowed:
        call()
        if op == "delete":
            assert not SavedFilter.objects.filter(pk=f.pk).exists()
            assert SavedFilter.all_objects.filter(pk=f.pk).exists()
        else:
            f.refresh_from_db()
            assert f.name == "Z"
    else:
        with pytest.raises(NotAllowed):
            call()


def test_search_hidden_after_soft_delete(team):
    f = make(team["owner"])
    services.delete_filter(actor=team["owner"], filter_id=f.pk)
    assert not services.list_filters(team["owner"]).exists()


def test_restore(team):
    f = make(team["owner"])
    services.delete_filter(actor=team["owner"], filter_id=f.pk)
    services.restore_filter(SavedFilter.all_objects.get(pk=f.pk))
    assert services.list_filters(team["owner"]).count() == 1


def test_favorites_replace_dedupe_and_order(team):
    owner, member = team["owner"], team["member"]
    assert services.list_favorites(owner) == []
    assert services.set_favorites(actor=owner, keys=["won", "saved:1", "won", "user:2"]) == [
        "won",
        "saved:1",
        "user:2",
    ]
    services.set_favorites(actor=member, keys=["lost"])
    assert services.set_favorites(actor=owner, keys=["user:2", "x"]) == ["user:2", "x"]
    assert services.list_favorites(member) == ["lost"]
    assert services.set_favorites(actor=owner, keys=[]) == []
    assert not FilterFavorite.objects.filter(membership=owner).exists()


def test_favorites_limit(team):
    ok = [f"k{i}" for i in range(services.MAX_FAVORITES)]
    assert len(services.set_favorites(actor=team["owner"], keys=ok + ok)) == 100
    with pytest.raises(InvalidData):
        services.set_favorites(actor=team["owner"], keys=[*ok, "extra"])
    assert len(services.list_favorites(team["owner"])) == 100


def test_only_the_creator_changes_who_sees_a_filter(team):
    shared = make(team["member"], visibility=Visibility.COMPANY)
    with pytest.raises(NotAllowed):
        services.update_filter(actor=team["owner"], filter_id=shared.pk, visibility="private")
    # Sending the same visibility back (a full form save) is fine.
    services.update_filter(actor=team["owner"], filter_id=shared.pk, visibility="company", name="Z")
    services.update_filter(actor=team["member"], filter_id=shared.pk, visibility="private")
    shared.refresh_from_db()
    assert (shared.name, shared.visibility) == ("Z", "private")
