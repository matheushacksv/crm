import pytest

from app.common.exceptions import Conflict, InvalidData, NotAllowed, NotFound
from app.companies.models import Company, Role
from app.customfields import services
from app.customfields.models import FieldDefinition, FieldGroup

pytestmark = pytest.mark.django_db

MANAGERS = ["owner", "admin"]
ALL_ROLES = ["owner", "admin", "member"]


def group(actor, name="Contact", entity="person") -> FieldGroup:
    return services.create_group(actor=actor, entity=entity, name=name)


def field(actor, name="Source", entity="person", **extra) -> FieldDefinition:
    return services.create_field(actor=actor, entity=entity, name=name, field_type="text", **extra)


def positions(entity="person") -> list[tuple[str, int]]:
    return [(g.name, g.position) for g in FieldGroup.objects.filter(entity=entity)]


@pytest.fixture
def owner(team):
    return team["owner"]


@pytest.fixture
def outsider(make_user, make_membership):
    other = Company.objects.create(name="Globex")
    return make_membership(make_user("out@example.com"), other, Role.OWNER)


class TestPermissions:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_everyone_reads(self, team, owner, role):
        g = group(owner)
        assert list(services.list_groups(team[role])) == [g]

    @pytest.mark.parametrize("role", ["member"])
    def test_members_cannot_write(self, team, owner, role):
        g = group(owner)
        actor = team[role]
        for call in (
            lambda: services.create_group(actor=actor, entity="person", name="X"),
            lambda: services.update_group(actor=actor, group_id=g.pk, name="X"),
            lambda: services.reorder_groups(actor=actor, entity="person", group_ids=[g.pk]),
            lambda: services.delete_group(actor=actor, group_id=g.pk),
        ):
            with pytest.raises(NotAllowed):
                call()

    @pytest.mark.parametrize("role", MANAGERS)
    def test_managers_write(self, team, role):
        actor = team[role]
        g = group(actor)
        assert services.update_group(actor=actor, group_id=g.pk, name=" New ").name == "New"
        services.delete_group(actor=actor, group_id=g.pk)
        assert not FieldGroup.objects.exists()


class TestCreateUpdate:
    def test_appends_per_entity(self, owner):
        group(owner, "A")
        group(owner, "B")
        group(owner, "C", entity="deal")
        assert positions() == [("A", 0), ("B", 1)]
        assert positions("deal") == [("C", 0)]

    def test_unknown_entity_and_blank_name(self, owner):
        with pytest.raises(InvalidData):
            group(owner, entity="nope")
        with pytest.raises(InvalidData):
            group(owner, "  ")

    def test_duplicate_name_is_case_insensitive(self, owner):
        group(owner, "Contact")
        with pytest.raises(Conflict):
            group(owner, "contact")
        group(owner, "Contact", entity="deal")

    def test_deleted_name_is_reusable(self, owner):
        g = group(owner, "Contact")
        services.delete_group(actor=owner, group_id=g.pk)
        assert group(owner, "Contact").position == 0

    def test_rename_conflict_and_self(self, owner):
        a, b = group(owner, "A"), group(owner, "B")
        with pytest.raises(Conflict):
            services.update_group(actor=owner, group_id=b.pk, name="a")
        assert services.update_group(actor=owner, group_id=a.pk, name="A").name == "A"
        with pytest.raises(InvalidData):
            services.update_group(actor=owner, group_id=a.pk, name=" ")


class TestTenancy:
    def test_other_company_group_is_not_found(self, owner, outsider):
        g = group(outsider)
        with pytest.raises(NotFound):
            services.update_group(actor=owner, group_id=g.pk, name="X")
        with pytest.raises(NotFound):
            services.delete_group(actor=owner, group_id=g.pk)
        assert list(services.list_groups(owner)) == []

    def test_other_company_group_on_a_field_is_invalid(self, owner, outsider):
        g = group(outsider)
        with pytest.raises(InvalidData, match="Unknown group"):
            field(owner, group_id=g.pk)
        f = field(owner)
        with pytest.raises(InvalidData, match="Unknown group"):
            services.update_field(actor=owner, field_id=f.pk, group_id=g.pk)


class TestReorderDelete:
    def test_reorder(self, owner):
        a, b, c = group(owner, "A"), group(owner, "B"), group(owner, "C")
        result = services.reorder_groups(actor=owner, entity="person", group_ids=[c.pk, a.pk, b.pk])
        assert [(g.name, g.position) for g in result] == [("C", 0), ("A", 1), ("B", 2)]

    @pytest.mark.parametrize("case", ["empty", "missing", "dup", "extra"])
    def test_reorder_must_list_every_group_once(self, owner, case):
        a, b = group(owner, "A"), group(owner, "B")
        other = group(owner, "D", entity="deal")
        ids = {
            "empty": [],
            "missing": [a.pk],
            "dup": [a.pk, a.pk],
            "extra": [a.pk, b.pk, other.pk],
        }[case]
        with pytest.raises(InvalidData):
            services.reorder_groups(actor=owner, entity="person", group_ids=ids)

    def test_reorder_unknown_entity(self, owner):
        with pytest.raises(InvalidData):
            services.reorder_groups(actor=owner, entity="nope", group_ids=[])

    def test_delete_ungroups_fields_and_renumbers(self, owner):
        group(owner, "A")
        b = group(owner, "B")
        group(owner, "C")
        f = field(owner, group_id=b.pk)
        services.delete_group(actor=owner, group_id=b.pk)
        f.refresh_from_db()
        assert (f.group_id, f.name, f.position) == (None, "Source", 0)
        assert positions() == [("A", 0), ("C", 1)]
        assert FieldGroup.all_objects.get(pk=b.pk).is_deleted


class TestFields:
    def test_create_with_group(self, owner):
        g = group(owner)
        assert field(owner, group_id=g.pk).group_id == g.pk
        assert field(owner, "Other").group_id is None

    def test_entity_mismatch(self, owner):
        g = group(owner, entity="deal")
        with pytest.raises(InvalidData, match="Unknown group"):
            field(owner, group_id=g.pk)

    def test_deleted_group_is_unknown(self, owner):
        g = group(owner)
        services.delete_group(actor=owner, group_id=g.pk)
        with pytest.raises(InvalidData, match="Unknown group"):
            field(owner, group_id=g.pk)

    def test_update_sets_and_clears_group(self, owner):
        g = group(owner)
        f = field(owner)
        assert services.update_field(actor=owner, field_id=f.pk, group_id=g.pk).group_id == g.pk
        assert services.update_field(actor=owner, field_id=f.pk, group_id=None).group_id is None
        f.refresh_from_db()
        assert f.group_id is None

    def test_update_entity_mismatch(self, owner):
        g = group(owner, entity="deal")
        f = field(owner)
        with pytest.raises(InvalidData, match="Unknown group"):
            services.update_field(actor=owner, field_id=f.pk, group_id=g.pk)

    def test_delete_and_restore_field_keep_group(self, owner):
        g = group(owner)
        f = field(owner, group_id=g.pk)
        services.delete_field(actor=owner, field_id=f.pk)
        deleted = FieldDefinition.all_objects.get(pk=f.pk)
        services.restore_field(deleted)
        assert FieldDefinition.objects.get(pk=f.pk).group_id == g.pk

    def test_restore_field_whose_group_is_gone(self, owner):
        g = group(owner)
        f = field(owner, group_id=g.pk)
        services.delete_field(actor=owner, field_id=f.pk)
        services.delete_group(actor=owner, group_id=g.pk)
        deleted = FieldDefinition.all_objects.get(pk=f.pk)
        assert deleted.group_id == g.pk  # deleted fields are not ungrouped
        services.restore_field(deleted)
        assert FieldDefinition.objects.get(pk=f.pk).group_id is None


class TestStaffLevel:
    def test_restore_group(self, owner):
        g = group(owner, "A")
        services.delete_group(actor=owner, group_id=g.pk)
        group(owner, "B")
        deleted = FieldGroup.all_objects.get(pk=g.pk)
        services.restore_group(deleted)
        services.restore_group(deleted)  # already alive: no-op
        assert positions() == [("B", 0), ("A", 1)]

    def test_restore_group_name_conflict(self, owner):
        g = group(owner, "A")
        services.delete_group(actor=owner, group_id=g.pk)
        group(owner, "a")
        with pytest.raises(Conflict):
            services.restore_group(FieldGroup.all_objects.get(pk=g.pk))
