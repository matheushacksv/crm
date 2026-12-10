import pytest

from app.common.exceptions import Conflict, InvalidData, NotAllowed, NotFound
from app.companies.models import Company, Role
from app.customfields import services
from app.customfields.models import FieldDefinition, FieldOption

pytestmark = pytest.mark.django_db

MANAGERS = ["owner", "admin"]
ALL_ROLES = ["owner", "admin", "member"]


def make(actor, name="Source", entity="person", field_type="text", **extra) -> FieldDefinition:
    return services.create_field(
        actor=actor, entity=entity, name=name, field_type=field_type, **extra
    )


@pytest.fixture
def owner(team):
    return team["owner"]


@pytest.fixture
def choice(owner) -> FieldDefinition:
    return make(owner, "Stage", field_type="single_option", options=["A", "B", "C"])


@pytest.fixture
def outsider(make_user, make_membership):
    other = Company.objects.create(name="Globex")
    return make_membership(make_user("out@example.com"), other, Role.OWNER)


def labels(field) -> list[str]:
    return list(FieldOption.objects.filter(field=field).values_list("label", flat=True))


def keys(entity="person") -> list[str]:
    return list(FieldDefinition.objects.filter(entity=entity).values_list("key", flat=True))


class TestCreate:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_managers_create(self, team, role):
        field = make(team[role], " Source ", is_required=True)
        assert (field.name, field.key, field.position, field.is_required) == (
            "Source",
            "source",
            0,
            True,
        )
        assert field.company == team[role].company

    def test_member_is_not_allowed(self, team):
        with pytest.raises(NotAllowed, match=r"Only owners and admins can manage custom fields\."):
            make(team["member"])
        assert not FieldDefinition.objects.exists()

    def test_positions_are_per_entity(self, owner):
        make(owner, "A")
        second = make(owner, "B")
        deal = make(owner, "A", entity="deal")
        assert (second.position, deal.position) == (1, 0)

    @pytest.mark.parametrize(
        ("name", "key"),
        [
            ("Origem do Lead", "origem_do_lead"),
            ("Série Ação", "serie_acao"),
            ("CNPJ / CPF", "cnpj_cpf"),
            ("!!!", "field"),
            ("x" * 100, "x" * 45),
        ],
    )
    def test_key_generation(self, owner, name, key):
        assert make(owner, name).key == key

    def test_key_is_deduped(self, owner):
        make(owner, "Origem Lead")
        make(owner, "origem-lead")  # different name per Lower(), same slug
        assert keys() == ["origem_lead", "origem_lead_2"]
        assert make(owner, "Origem_lead!").key == "origem_lead_3"

    def test_key_is_deduped_against_deleted_fields(self, owner):
        first = make(owner, "Source")
        services.delete_field(actor=owner, field_id=first.pk)
        assert make(owner, "Source").key == "source_2"

    def test_empty_slug_falls_back_and_dedupes(self, owner):
        assert [make(owner, "!!!").key, make(owner, "???").key] == ["field", "field_2"]

    def test_key_may_repeat_across_entities(self, owner):
        assert make(owner, "Source", entity="deal").key == make(owner, "Source").key

    @pytest.mark.parametrize("name", ["", "   "])
    def test_blank_name(self, owner, name):
        with pytest.raises(InvalidData):
            make(owner, name)

    def test_duplicate_name_is_a_conflict(self, owner):
        make(owner, "Source")
        with pytest.raises(Conflict):
            make(owner, " SOURCE ")
        make(owner, "Source", entity="deal")  # other entity is fine

    def test_deleted_name_can_be_reused(self, owner):
        field = make(owner, "Source")
        services.delete_field(actor=owner, field_id=field.pk)
        assert make(owner, "Source").position == 0

    def test_same_name_in_another_company(self, owner, outsider):
        make(owner, "Source")
        make(outsider, "Source")

    def test_unknown_entity_and_type(self, owner):
        with pytest.raises(InvalidData):
            make(owner, entity="nope")
        with pytest.raises(InvalidData):
            make(owner, field_type="nope")

    def test_option_field_with_options(self, owner):
        field = make(owner, "Kind", field_type="multiple_options", options=[" Web ", "Ads"])
        assert labels(field) == ["Web", "Ads"]
        assert list(field.options.values_list("position", flat=True)) == [0, 1]

    @pytest.mark.parametrize("field_type", ["single_option", "multiple_options"])
    def test_option_types_need_options(self, owner, field_type):
        with pytest.raises(InvalidData):
            make(owner, field_type=field_type)

    def test_other_types_reject_options(self, owner):
        with pytest.raises(InvalidData):
            make(owner, options=["A"])

    @pytest.mark.parametrize("options", [["A", " "], ["A", "a"], ["A", " A "]])
    def test_bad_option_labels(self, owner, options):
        with pytest.raises(InvalidData):
            make(owner, field_type="single_option", options=options)
        assert not FieldDefinition.objects.exists()


class TestRead:
    @pytest.mark.parametrize("role", ALL_ROLES)
    def test_every_member_reads(self, team, owner, choice, role):
        assert list(services.list_fields(team[role])) == [choice]
        found = services.get_field(team[role], choice.pk)
        assert [o.label for o in found.options.all()] == ["A", "B", "C"]

    def test_filters(self, owner, choice):
        from django.db.models import Q

        make(owner, "Deal one", entity="deal")
        assert services.list_fields(owner, filters=Q(entity="deal")).count() == 1
        assert services.list_fields(owner, filters=None).count() == 2

    def test_isolation(self, owner, choice, outsider):
        assert not services.list_fields(outsider).exists()
        with pytest.raises(NotFound):
            services.get_field(outsider, choice.pk)

    def test_deleted_are_hidden(self, owner, choice):
        services.delete_field(actor=owner, field_id=choice.pk)
        with pytest.raises(NotFound):
            services.get_field(owner, choice.pk)

    def test_deleted_options_are_not_prefetched(self, owner, choice):
        option = choice.options.first()
        option.soft_delete()
        assert [o.label for o in services.get_field(owner, choice.pk).options.all()] == ["B", "C"]


class TestUpdate:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_managers_update(self, team, role):
        field = make(team["owner"])
        updated = services.update_field(
            actor=team[role], field_id=field.pk, name=" New ", is_required=True
        )
        assert (updated.name, updated.is_required, updated.key) == ("New", True, "source")

    def test_member_is_not_allowed(self, team, owner):
        field = make(owner)
        with pytest.raises(NotAllowed):
            services.update_field(actor=team["member"], field_id=field.pk, name="X")

    def test_other_tenant_not_found(self, owner, outsider):
        field = make(owner)
        with pytest.raises(NotFound):
            services.update_field(actor=outsider, field_id=field.pk, name="X")

    @pytest.mark.parametrize("attr", ["key", "entity", "field_type"])
    def test_immutable(self, owner, attr):
        field = make(owner)
        with pytest.raises(InvalidData, match="cannot be changed"):
            services.update_field(actor=owner, field_id=field.pk, **{attr: "x"})

    def test_unknown_attribute(self, owner):
        field = make(owner)
        with pytest.raises(InvalidData, match="Unknown"):
            services.update_field(actor=owner, field_id=field.pk, color="red")

    def test_blank_and_duplicate_name(self, owner):
        field = make(owner)
        make(owner, "Other")
        with pytest.raises(InvalidData):
            services.update_field(actor=owner, field_id=field.pk, name=" ")
        with pytest.raises(Conflict):
            services.update_field(actor=owner, field_id=field.pk, name="other")

    def test_rename_to_own_name_in_other_case(self, owner):
        field = make(owner)
        services.update_field(actor=owner, field_id=field.pk, name="SOURCE")
        field.refresh_from_db()
        assert (field.name, field.key) == ("SOURCE", "source")

    def test_noop(self, owner):
        field = make(owner)
        assert services.update_field(actor=owner, field_id=field.pk).name == "Source"

    def test_options_for_non_option_type(self, owner):
        field = make(owner)
        with pytest.raises(InvalidData):
            services.update_field(actor=owner, field_id=field.pk, options=[{"label": "A"}])

    def test_options_relabel_reorder_add_remove(self, owner, choice):
        a, b, c = choice.options.all()
        services.update_field(
            actor=owner,
            field_id=choice.pk,
            options=[
                {"id": c.pk, "label": "C2"},
                {"id": None, "label": "New"},
                {"id": a.pk, "label": "A"},
            ],
        )
        live = list(FieldOption.objects.filter(field=choice).order_by("position"))
        assert [(o.pk, o.label, o.position) for o in live] == [
            (c.pk, "C2", 0),
            (live[1].pk, "New", 1),
            (a.pk, "A", 2),
        ]
        assert live[1].pk not in (a.pk, b.pk, c.pk)
        assert FieldOption.all_objects.get(pk=b.pk).is_deleted
        assert FieldOption.all_objects.filter(field=choice).count() == 4

    def test_options_swap_labels(self, owner, choice):
        a, b, _c = choice.options.all()
        services.update_field(
            actor=owner,
            field_id=choice.pk,
            options=[{"id": a.pk, "label": "B"}, {"id": b.pk, "label": "A"}],
        )
        assert labels(choice) == ["B", "A"]

    def test_new_option_may_reuse_removed_label(self, owner, choice):
        a = choice.options.first()
        services.update_field(actor=owner, field_id=choice.pk, options=[{"label": "A"}])
        assert not FieldOption.objects.filter(pk=a.pk).exists()
        assert labels(choice) == ["A"]

    def test_foreign_or_unknown_option_id(self, owner, choice):
        other = make(owner, "Other", field_type="single_option", options=["Z"])
        foreign = other.options.first()
        for bad in (foreign.pk, 999999):
            with pytest.raises(InvalidData):
                services.update_field(
                    actor=owner, field_id=choice.pk, options=[{"id": bad, "label": "Z"}]
                )
        assert labels(choice) == ["A", "B", "C"]

    def test_deleted_option_id_is_unknown(self, owner, choice):
        option = choice.options.first()
        option.soft_delete()
        with pytest.raises(InvalidData):
            services.update_field(
                actor=owner, field_id=choice.pk, options=[{"id": option.pk, "label": "A"}]
            )

    def test_option_list_rules(self, owner, choice):
        a = choice.options.first()
        for bad in (
            [],
            [{"label": " "}],
            [{"label": "X"}, {"label": "x"}],
            [{"id": a.pk, "label": "A"}, {"id": a.pk, "label": "B"}],
        ):
            with pytest.raises(InvalidData):
                services.update_field(actor=owner, field_id=choice.pk, options=bad)
        assert labels(choice) == ["A", "B", "C"]


class TestReorder:
    @pytest.fixture
    def three(self, owner):
        return [make(owner, name) for name in ("A", "B", "C")]

    @pytest.mark.parametrize("role", MANAGERS)
    def test_managers_reorder(self, team, three, role):
        a, b, c = three
        result = services.reorder_fields(
            actor=team[role], entity="person", field_ids=[c.pk, a.pk, b.pk]
        )
        assert [f.name for f in result] == ["C", "A", "B"]
        assert [f.position for f in result] == [0, 1, 2]
        assert [f.name for f in FieldDefinition.objects.filter(entity="person")] == [
            "C",
            "A",
            "B",
        ]

    def test_member_is_not_allowed(self, team, three):
        with pytest.raises(NotAllowed):
            services.reorder_fields(
                actor=team["member"], entity="person", field_ids=[f.pk for f in three]
            )

    def test_must_list_every_field_once(self, owner, three):
        a, b, c = three
        deal = make(owner, "D", entity="deal")
        for ids in ([a.pk, b.pk], [a.pk, a.pk, b.pk, c.pk], [a.pk, b.pk, c.pk, deal.pk], []):
            with pytest.raises(InvalidData):
                services.reorder_fields(actor=owner, entity="person", field_ids=ids)

    def test_unknown_entity(self, owner):
        with pytest.raises(InvalidData):
            services.reorder_fields(actor=owner, entity="nope", field_ids=[1])

    def test_other_tenant_ids_are_rejected(self, owner, outsider, three):
        theirs = make(outsider, "X")
        with pytest.raises(InvalidData):
            services.reorder_fields(actor=owner, entity="person", field_ids=[theirs.pk])


class TestDeleteRestore:
    @pytest.mark.parametrize("role", MANAGERS)
    def test_managers_delete(self, team, owner, role):
        field = make(owner)
        services.delete_field(actor=team[role], field_id=field.pk)
        assert FieldDefinition.all_objects.get(pk=field.pk).is_deleted

    def test_member_is_not_allowed(self, team, owner):
        field = make(owner)
        with pytest.raises(NotAllowed):
            services.delete_field(actor=team["member"], field_id=field.pk)
        assert FieldDefinition.objects.filter(pk=field.pk).exists()

    def test_other_tenant_not_found(self, owner, outsider):
        field = make(owner)
        with pytest.raises(NotFound):
            services.delete_field(actor=outsider, field_id=field.pk)

    def test_delete_renumbers_and_cascades_to_options(self, owner, choice):
        after = make(owner, "After")
        services.delete_field(actor=owner, field_id=choice.pk)
        after.refresh_from_db()
        assert after.position == 0
        assert not FieldOption.objects.exists()
        stamps = FieldOption.all_objects.values_list("deleted_at", flat=True)
        assert set(stamps) == {FieldDefinition.all_objects.get(pk=choice.pk).deleted_at}

    def test_restore_appends_and_brings_options_back(self, owner, choice):
        make(owner, "After")
        services.delete_field(actor=owner, field_id=choice.pk)
        field = FieldDefinition.all_objects.get(pk=choice.pk)
        services.restore_field(field)
        assert not field.is_deleted
        assert field.position == 1
        assert labels(choice) == ["A", "B", "C"]
        assert FieldDefinition.objects.get(pk=choice.pk).position == 1

    def test_restore_keeps_separately_deleted_options(self, owner, choice):
        _a, b, c = choice.options.all()
        services.update_field(
            actor=owner,
            field_id=choice.pk,
            options=[{"id": b.pk, "label": "B"}, {"id": c.pk, "label": "C"}],
        )
        services.delete_field(actor=owner, field_id=choice.pk)
        services.restore_field(FieldDefinition.all_objects.get(pk=choice.pk))
        assert labels(choice) == ["B", "C"]

    def test_restore_name_conflict(self, owner):
        field = make(owner, "Source")
        services.delete_field(actor=owner, field_id=field.pk)
        make(owner, "source")
        with pytest.raises(Conflict):
            services.restore_field(FieldDefinition.all_objects.get(pk=field.pk))
        assert FieldDefinition.all_objects.get(pk=field.pk).is_deleted

    def test_restore_alive_is_a_noop(self, owner):
        field = make(owner)
        services.restore_field(field)
        assert not FieldDefinition.objects.get(pk=field.pk).is_deleted


class TestOptionStaffServices:
    def test_soft_delete_and_restore(self, owner, choice):
        a = choice.options.first()
        services.soft_delete_option(a)
        assert [(o.label, o.position) for o in choice.options.all()] == [("B", 0), ("C", 1)]
        services.restore_option(FieldOption.all_objects.get(pk=a.pk))
        assert [(o.label, o.position) for o in choice.options.all()] == [
            ("B", 0),
            ("C", 1),
            ("A", 2),
        ]

    def test_last_option_cannot_be_deleted(self, owner):
        field = make(owner, field_type="single_option", options=["Only"])
        with pytest.raises(Conflict):
            services.soft_delete_option(field.options.get())

    def test_restore_conflicts(self, owner, choice):
        a = choice.options.first()
        services.soft_delete_option(a)
        services.update_field(
            actor=owner,
            field_id=choice.pk,
            options=[
                {"label": "A"},
                *[{"id": o.pk, "label": o.label} for o in choice.options.all()],
            ],
        )
        with pytest.raises(Conflict, match="label"):
            services.restore_option(FieldOption.all_objects.get(pk=a.pk))

    def test_restore_option_of_deleted_field(self, owner, choice):
        option = choice.options.first()
        option.soft_delete()
        services.soft_delete_field(choice)
        with pytest.raises(Conflict, match="Restore the field first"):
            services.restore_option(FieldOption.all_objects.get(pk=option.pk))


def test_prepare_new_field(owner):
    make(owner, "Source")
    field = FieldDefinition(
        company=owner.company, entity="person", name="Source!", field_type="text"
    )
    services.prepare_new_field(field)
    assert (field.key, field.position) == ("source_2", 1)


class TestRaces:
    """The pre-checks pass but a concurrent writer wins: the DB constraint maps to Conflict."""

    def test_create(self, owner, monkeypatch):
        make(owner, "Source")
        monkeypatch.setattr(services, "name_taken", lambda *a, **k: False)
        with pytest.raises(Conflict):
            make(owner, "source")

    def test_update(self, owner, monkeypatch):
        field = make(owner, "Source")
        make(owner, "Other")
        monkeypatch.setattr(services, "name_taken", lambda *a, **k: False)
        with pytest.raises(Conflict):
            services.update_field(actor=owner, field_id=field.pk, name="other")


class TestSetOptionsStaff:
    def test_rejects_non_option_field(self, owner):
        field = make(owner)
        with pytest.raises(InvalidData):
            services.set_options(field, [])

    def test_applies_without_actor(self, owner, choice):
        services.set_options(choice, [{"id": None, "label": "Z"}])
        assert labels(choice) == ["Z"]
