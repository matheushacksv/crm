import pytest
from django.db.models import Q

from app.common.exceptions import Conflict, InvalidData, NotFound
from app.companies.models import Company, Role
from app.tags import services
from app.tags.models import Tag, TagEntity

pytestmark = pytest.mark.django_db

ALL_ROLES = ["owner", "admin", "member"]


@pytest.fixture
def tag(team) -> Tag:
    return services.create_tag(actor=team["owner"], name="VIP", color="#ff0000")


@pytest.fixture
def outsider(make_user, make_membership):
    globex = Company.objects.create(name="Globex")
    return make_membership(make_user("out@example.com"), globex, Role.OWNER)


class TestCreate:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_create(self, team, role):
        tag = services.create_tag(actor=team[role], name="  Hot ")
        assert tag.name == "Hot"
        assert tag.color == "#808080"
        assert tag.company == team[role].company
        assert tag.owner is None

    def test_color_is_uppercased(self, tag):
        assert tag.color == "#FF0000"

    @pytest.mark.parametrize("color", ["red", "#fff", "#GGGGGG", "#1234567", ""])
    def test_invalid_color(self, team, color):
        with pytest.raises(InvalidData):
            services.create_tag(actor=team["owner"], name="x", color=color)

    def test_blank_name(self, team):
        with pytest.raises(InvalidData):
            services.create_tag(actor=team["owner"], name="   ")

    @pytest.mark.parametrize("name", ["VIP", "vip", " Vip "])
    def test_duplicate_is_case_insensitive(self, team, tag, name):
        with pytest.raises(Conflict, match="already exists"):
            services.create_tag(actor=team["member"], name=name)

    def test_same_name_in_another_company(self, outsider, tag):
        assert services.create_tag(actor=outsider, name="VIP").pk != tag.pk

    def test_deleted_name_can_be_reused(self, team, tag):
        services.delete_tag(actor=team["owner"], tag_id=tag.pk)
        assert services.create_tag(actor=team["owner"], name="vip").pk != tag.pk

    def test_integrity_error_becomes_conflict(self, team, tag, monkeypatch):
        monkeypatch.setattr(services, "_name_taken", lambda *a, **k: False)
        with pytest.raises(Conflict):
            services.create_tag(actor=team["owner"], name="vip")


class TestRead:
    def test_list_and_get(self, team, tag):
        assert list(services.list_tags(team["member"])) == [tag]
        assert services.get_tag(team["member"], tag.pk) == tag

    def test_tenant_isolation(self, outsider, tag):
        assert not services.list_tags(outsider).exists()
        with pytest.raises(NotFound):
            services.get_tag(outsider, tag.pk)


class TestUpdate:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_update(self, team, tag, role):
        updated = services.update_tag(actor=team[role], tag_id=tag.pk, name="Gold", color="#00ff00")
        assert (updated.name, updated.color) == ("Gold", "#00FF00")
        tag.refresh_from_db()
        assert (tag.name, tag.color) == ("Gold", "#00FF00")

    def test_rename_to_itself_with_other_case(self, team, tag):
        assert services.update_tag(actor=team["owner"], tag_id=tag.pk, name="vip").name == "vip"

    def test_duplicate_name(self, team, tag):
        other = services.create_tag(actor=team["owner"], name="Other")
        with pytest.raises(Conflict):
            services.update_tag(actor=team["owner"], tag_id=other.pk, name="VIP")

    def test_integrity_error_becomes_conflict(self, team, tag, monkeypatch):
        other = services.create_tag(actor=team["owner"], name="Other")
        monkeypatch.setattr(services, "_name_taken", lambda *a, **k: False)
        with pytest.raises(Conflict):
            services.update_tag(actor=team["owner"], tag_id=other.pk, name="vip")

    def test_invalid_values(self, team, tag):
        with pytest.raises(InvalidData):
            services.update_tag(actor=team["owner"], tag_id=tag.pk, color="nope")
        with pytest.raises(InvalidData):
            services.update_tag(actor=team["owner"], tag_id=tag.pk, name=" ")

    def test_unknown_field(self, team, tag):
        with pytest.raises(InvalidData, match="company"):
            services.update_tag(actor=team["owner"], tag_id=tag.pk, company="x")

    def test_other_tenant(self, outsider, tag):
        with pytest.raises(NotFound):
            services.update_tag(actor=outsider, tag_id=tag.pk, name="x")


class TestDelete:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_role_can_delete(self, team, tag, role):
        services.delete_tag(actor=team[role], tag_id=tag.pk)
        assert not Tag.objects.exists()
        assert Tag.all_objects.get(pk=tag.pk).is_deleted
        with pytest.raises(NotFound):
            services.get_tag(team[role], tag.pk)

    def test_other_tenant(self, outsider, tag):
        with pytest.raises(NotFound):
            services.delete_tag(actor=outsider, tag_id=tag.pk)
        assert Tag.objects.count() == 1


class TestRestore:
    def test_restore(self, team, tag):
        services.soft_delete_tag(tag)
        services.restore_tag(tag)
        assert Tag.objects.filter(pk=tag.pk).exists()

    def test_restore_alive_is_noop(self, tag):
        services.restore_tag(tag)
        assert Tag.objects.filter(pk=tag.pk).exists()

    def test_restore_name_clash(self, team, tag):
        services.soft_delete_tag(tag)
        services.create_tag(actor=team["owner"], name="vip")
        with pytest.raises(Conflict):
            services.restore_tag(tag)
        assert Tag.all_objects.get(pk=tag.pk).is_deleted


class TestEntity:
    def test_defaults_to_person(self, tag):
        assert tag.entity == TagEntity.PERSON

    def test_same_name_allowed_in_another_entity(self, team, tag):
        other = services.create_tag(actor=team["owner"], name="vip", entity=TagEntity.CORPORATION)
        assert other.entity == TagEntity.CORPORATION

    def test_duplicate_within_entity(self, team):
        services.create_tag(actor=team["owner"], name="Hot", entity=TagEntity.DEAL)
        with pytest.raises(Conflict):
            services.create_tag(actor=team["owner"], name="hot", entity=TagEntity.DEAL)

    def test_invalid_entity(self, team):
        with pytest.raises(InvalidData, match="Invalid tag entity"):
            services.create_tag(actor=team["owner"], name="x", entity="planet")

    def test_rename_checks_only_its_entity(self, team, tag):
        deal = services.create_tag(actor=team["owner"], name="Deal tag", entity=TagEntity.DEAL)
        renamed = services.update_tag(actor=team["owner"], tag_id=deal.pk, name="VIP")
        assert renamed.name == "VIP"

    def test_restore_checks_only_its_entity(self, team, tag):
        services.delete_tag(actor=team["owner"], tag_id=tag.pk)
        services.create_tag(actor=team["owner"], name="VIP", entity=TagEntity.CORPORATION)
        services.restore_tag(Tag.all_objects.get(pk=tag.pk))
        assert Tag.objects.filter(pk=tag.pk).exists()

    def test_list_filter(self, team, tag):
        services.create_tag(actor=team["owner"], name="C", entity=TagEntity.CORPORATION)
        assert list(services.list_tags(team["member"], filters=Q(entity="person"))) == [tag]
