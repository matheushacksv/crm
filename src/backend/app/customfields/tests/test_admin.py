import pytest
from django.contrib import admin
from django.urls import reverse

from app.common.tests.admin_helpers import inline_data
from app.customfields import services
from app.customfields.admin import FieldDefinitionAdmin, FieldOptionAdmin
from app.customfields.models import FieldDefinition, FieldOption

pytestmark = pytest.mark.django_db


@pytest.fixture
def field(team) -> FieldDefinition:
    return services.create_field(
        actor=team["owner"],
        entity="person",
        name="Kind",
        field_type="single_option",
        options=["A", "B"],
    )


def url(name, *args):
    return reverse(f"admin:customfields_{name}", args=args)


def action(client, model, name, objs):
    return client.post(
        url(f"{model}_changelist"),
        {"action": name, "_selected_action": [o.pk for o in objs]},
        follow=True,
    )


def rows(field, labels):
    return [
        {"id": o.pk, "field": field.pk, "label": o.label, "position": o.position}
        for o in field.options.all()
    ] + [{"label": label, "position": 9} for label in labels]


def add_data(company, field_type="text", labels=(), **extra):
    data = {
        "company": company.pk,
        "entity": "person",
        "name": "Source",
        "field_type": field_type,
        "all_stages": "on",
        **extra,
    }
    data.update(
        inline_data(
            "options", [{"label": label, "position": i} for i, label in enumerate(labels)], 0
        )
    )
    return data


def test_registration():
    assert isinstance(admin.site._registry[FieldDefinition], FieldDefinitionAdmin)
    assert isinstance(admin.site._registry[FieldOption], FieldOptionAdmin)


def test_pages_load(admin_client, field):
    option = field.options.first()
    for name, args in [
        ("fielddefinition_changelist", ()),
        ("fielddefinition_add", ()),
        ("fielddefinition_change", (field.pk,)),
        ("fieldoption_changelist", ()),
        ("fieldoption_change", (option.pk,)),
    ]:
        assert admin_client.get(url(name, *args)).status_code == 200, name


def test_option_add_is_disabled(admin_client):
    assert admin_client.get(url("fieldoption_add")).status_code == 403


@pytest.mark.parametrize("term", ["Kind", "kind", "Acme"])
def test_search(admin_client, field, term):
    response = admin_client.get(url("fielddefinition_changelist"), {"q": term})
    assert list(response.context["cl"].result_list) == [field]


def test_filters(admin_client, team, field):
    gone = services.create_field(actor=team["owner"], entity="deal", name="Gone", field_type="text")
    services.delete_field(actor=team["owner"], field_id=gone.pk)
    get = lambda q: list(  # noqa: E731
        admin_client.get(url("fielddefinition_changelist"), q).context["cl"].result_list
    )
    assert get({"deleted": "yes"}) == [gone]
    assert get({"deleted": "no"}) == [field]
    assert get({"entity": "deal"}) == [gone]
    assert get({"field_type": "single_option"}) == [field]


def test_hard_delete_is_disabled(admin_client, field):
    assert admin_client.get(url("fielddefinition_delete", field.pk)).status_code == 403
    assert admin_client.get(url("fieldoption_delete", field.options.first().pk)).status_code == 403
    assert (
        not admin_client.get(url("fielddefinition_change", field.pk))
        .context["inline_admin_formsets"][0]
        .formset.can_delete
    )


def test_soft_delete_and_restore_field(admin_client, field):
    action(admin_client, "fielddefinition", "soft_delete_selected", [field])
    assert not FieldDefinition.objects.exists()
    assert not FieldOption.objects.exists()
    action(admin_client, "fielddefinition", "restore_selected", [field])
    assert FieldDefinition.objects.count() == 1
    assert FieldOption.objects.count() == 2


def test_restore_name_clash_is_reported(admin_client, team, field):
    services.delete_field(actor=team["owner"], field_id=field.pk)
    services.create_field(actor=team["owner"], entity="person", name="kind", field_type="text")
    response = action(admin_client, "fielddefinition", "restore_selected", [field])
    assert "already exists" in response.content.decode()
    assert FieldDefinition.all_objects.get(pk=field.pk).is_deleted


def test_soft_delete_and_restore_option(admin_client, field):
    option = field.options.first()
    action(admin_client, "fieldoption", "soft_delete_selected", [option])
    assert FieldOption.objects.count() == 1
    action(admin_client, "fieldoption", "restore_selected", [option])
    assert FieldOption.objects.count() == 2


def test_last_option_delete_is_reported(admin_client, team):
    single = services.create_field(
        actor=team["owner"], entity="deal", name="One", field_type="single_option", options=["x"]
    )
    response = action(
        admin_client, "fieldoption", "soft_delete_selected", list(single.options.all())
    )
    assert "at least one option" in response.content.decode()
    assert FieldOption.objects.count() == 1


def test_add_generates_key_and_position(admin_client, team, company, field):
    response = admin_client.post(
        url("fielddefinition_add"), add_data(company, name=" Origem do Lead ")
    )
    assert response.status_code == 302
    created = FieldDefinition.objects.get(name="Origem do Lead")
    assert (created.key, created.position, created.company) == ("origem_do_lead", 1, company)


def test_add_option_field_with_inline_options(admin_client, company):
    response = admin_client.post(
        url("fielddefinition_add"), add_data(company, "multiple_options", ["Web", "Ads"])
    )
    assert response.status_code == 302
    created = FieldDefinition.objects.get(name="Source")
    assert [(o.label, o.company) for o in created.options.all()] == [
        ("Web", company),
        ("Ads", company),
    ]


@pytest.mark.parametrize(
    ("field_type", "labels"),
    [("single_option", []), ("text", ["x"]), ("single_option", ["a", "A"])],
)
def test_add_rejects_bad_options(admin_client, company, field_type, labels):
    response = admin_client.post(url("fielddefinition_add"), add_data(company, field_type, labels))
    assert response.status_code == 200
    assert not FieldDefinition.objects.exists()


def test_add_duplicate_name_is_a_form_error(admin_client, company, field):
    response = admin_client.post(
        url("fielddefinition_add"),
        add_data(company, "single_option", ["x"], name="KIND"),
    )
    assert response.status_code == 200
    assert "already exists" in response.content.decode()
    assert FieldDefinition.objects.count() == 1


def test_change_keeps_key_type_entity_and_company(admin_client, field):
    other = {"company": 1, "entity": "deal", "field_type": "text", "key": "hacked"}
    data = {
        "name": "Renamed",
        "all_stages": "on",
        **other,
        **inline_data("options", rows(field, []), 2),
    }
    response = admin_client.post(url("fielddefinition_change", field.pk), data)
    assert response.status_code == 302
    field.refresh_from_db()
    assert field.name == "Renamed"
    assert (field.key, field.entity, field.field_type) == ("kind", "person", "single_option")


def test_change_duplicate_name_is_a_form_error(admin_client, team, field):
    services.create_field(actor=team["owner"], entity="person", name="Other", field_type="text")
    data = {"name": "other", "all_stages": "on", **inline_data("options", rows(field, []), 2)}
    response = admin_client.post(url("fielddefinition_change", field.pk), data)
    assert response.status_code == 200
    field.refresh_from_db()
    assert field.name == "Kind"


def test_change_adds_an_option_inline(admin_client, field):
    data = {"name": "Kind", "all_stages": "on", **inline_data("options", rows(field, ["C"]), 2)}
    assert admin_client.post(url("fielddefinition_change", field.pk), data).status_code == 302
    assert [o.label for o in field.options.all()] == ["A", "B", "C"]


def test_option_change_form(admin_client, field):
    option = field.options.first()
    response = admin_client.post(
        url("fieldoption_change", option.pk), {"label": " Alpha ", "position": 0}
    )
    assert response.status_code == 302
    option.refresh_from_db()
    assert option.label == "Alpha"


def test_option_change_duplicate_label_is_rejected(admin_client, field):
    option = field.options.first()
    response = admin_client.post(
        url("fieldoption_change", option.pk), {"label": "b", "position": 0}
    )
    assert response.status_code == 200
    option.refresh_from_db()
    assert option.label == "A"


def test_inline_with_invalid_row_is_a_form_error(admin_client, company):
    data = add_data(company, "single_option", ["x" * 101])
    assert admin_client.post(url("fielddefinition_add"), data).status_code == 200
    assert not FieldDefinition.objects.exists()


def test_change_swaps_option_labels_in_one_submit(admin_client, field):
    a, b = field.options.all()
    swapped = [
        {"id": a.pk, "field": field.pk, "label": "B", "position": 0},
        {"id": b.pk, "field": field.pk, "label": "A", "position": 1},
    ]
    data = {"name": "Kind", "all_stages": "on", **inline_data("options", swapped, 2)}
    assert admin_client.post(url("fielddefinition_change", field.pk), data).status_code == 302
    assert [(o.pk, o.label) for o in field.options.all()] == [(a.pk, "B"), (b.pk, "A")]


def test_change_reorders_options_by_position(admin_client, field):
    a, b = field.options.all()
    moved = [
        {"id": a.pk, "field": field.pk, "label": "A", "position": 5},
        {"id": b.pk, "field": field.pk, "label": "B", "position": 1},
    ]
    data = {"name": "Kind", "all_stages": "on", **inline_data("options", moved, 2)}
    assert admin_client.post(url("fielddefinition_change", field.pk), data).status_code == 302
    assert [o.label for o in field.options.all()] == ["B", "A"]


def test_change_without_options_is_a_form_error(admin_client, field):
    blank = [
        {"id": o.pk, "field": field.pk, "label": "", "position": 0} for o in field.options.all()
    ]
    data = {"name": "Kind", "all_stages": "on", **inline_data("options", blank, 2)}
    response = admin_client.post(url("fielddefinition_change", field.pk), data)
    assert response.status_code == 200
    assert [o.label for o in field.options.all()] == ["A", "B"]  # blank label: required error


def test_change_with_duplicate_labels_is_a_form_error(admin_client, field):
    a, b = field.options.all()
    dup = [
        {"id": a.pk, "field": field.pk, "label": "x", "position": 0},
        {"id": b.pk, "field": field.pk, "label": "X", "position": 1},
    ]
    data = {"name": "Kind", "all_stages": "on", **inline_data("options", dup, 2)}
    response = admin_client.post(url("fielddefinition_change", field.pk), data)
    assert response.status_code == 200
    assert "must be unique" in response.content.decode()
    assert [o.label for o in field.options.all()] == ["A", "B"]


def test_service_error_while_saving_options_is_a_message(admin_client, field, monkeypatch):
    from app.common.exceptions import Conflict

    def boom(*args, **kwargs):
        raise Conflict("Concurrent change.")

    monkeypatch.setattr(services, "set_options", boom)
    data = {"name": "Kind", "all_stages": "on", **inline_data("options", rows(field, []), 2)}
    response = admin_client.post(url("fielddefinition_change", field.pk), data, follow=True)
    assert "Concurrent change." in response.content.decode()


def test_non_option_field_page_saves_without_options(admin_client, team):
    text = services.create_field(actor=team["owner"], entity="deal", name="Note", field_type="text")
    data = {"name": "Notes", "all_stages": "on", **inline_data("options", [], 0)}
    assert admin_client.post(url("fielddefinition_change", text.pk), data).status_code == 302


def test_add_option_field_without_options_explains_why(admin_client, company):
    response = admin_client.post(url("fielddefinition_add"), add_data(company, "single_option"))
    assert response.status_code == 200
    assert "at least one option" in response.content.decode()


def test_standard_deal_field_admin(admin_client, team):
    from app.customfields.admin import StandardDealFieldAdmin
    from app.customfields.models import StandardDealField
    from app.pipelines import services as pipeline_services

    assert isinstance(admin.site._registry[StandardDealField], StandardDealFieldAdmin)
    company = team["owner"].company
    stage = pipeline_services.create_pipeline(
        actor=team["owner"], name="P", stages=["A"]
    ).stages.get()
    data = {
        "company": company.pk,
        "key": "value",
        "is_important": "on",
        "is_required": "on",
        "stages": [stage.pk],
    }
    assert admin_client.post(url("standarddealfield_add"), data).status_code == 302
    row = StandardDealField.objects.get()
    assert (row.is_important, row.is_required, row.all_stages) == (True, True, False)
    assert list(row.stages.all()) == [stage]
    assert admin_client.get(url("standarddealfield_changelist")).status_code == 200
    assert admin_client.get(url("standarddealfield_change", row.pk)).status_code == 200
    data["key"] = "person"
    assert admin_client.post(url("standarddealfield_change", row.pk), data).status_code == 302
    data["all_stages"] = "on"  # "all stages" stores no explicit set
    assert admin_client.post(url("standarddealfield_change", row.pk), data).status_code == 302
    row.refresh_from_db()
    assert (row.all_stages, row.stages.count()) == (True, 0)
    del data["all_stages"], data["stages"]
    response = admin_client.post(url("standarddealfield_change", row.pk), data)
    assert "Pick at least one stage" in response.content.decode()


def test_admin_rejects_other_company_stage(admin_client, team, make_user, make_membership):
    from app.companies.models import Company, Role
    from app.customfields.models import StandardDealField
    from app.pipelines import services as pipeline_services

    globex = Company.objects.create(name="Globex")
    owner = make_membership(make_user("g@example.com"), globex, Role.OWNER)
    foreign = pipeline_services.create_pipeline(actor=owner, name="T", stages=["X"]).stages.get()
    data = {
        "company": team["owner"].company.pk,
        "key": "value",
        "stages": [foreign.pk],
    }
    response = admin_client.post(url("standarddealfield_add"), data)
    assert response.status_code == 200
    assert "Unknown stage" in response.content.decode()
    assert not StandardDealField.objects.exists()


def test_field_definition_admin_rejects_rules_on_non_deal(admin_client, company, team):
    response = admin_client.post(url("fielddefinition_add"), add_data(company, is_important="on"))
    assert response.status_code == 200
    assert "only apply to deal fields" in response.content.decode()
    assert not FieldDefinition.objects.exists()


def test_standard_deal_field_admin_invalid_form_is_a_form_error(admin_client):
    response = admin_client.post(url("standarddealfield_add"), {"key": "value"})
    assert response.status_code == 200


class TestGroupAdmin:
    @pytest.fixture
    def group(self, team):
        return services.create_group(actor=team["owner"], entity="person", name="Contact")

    def test_registration_and_pages(self, admin_client, group):
        from app.customfields.admin import FieldGroupAdmin
        from app.customfields.models import FieldGroup

        assert isinstance(admin.site._registry[FieldGroup], FieldGroupAdmin)
        for name, args in [
            ("fieldgroup_changelist", ()),
            ("fieldgroup_add", ()),
            ("fieldgroup_change", (group.pk,)),
        ]:
            assert admin_client.get(url(name, *args)).status_code == 200, name
        assert admin_client.get(url("fieldgroup_delete", group.pk)).status_code == 403

    def test_search_and_filter(self, admin_client, group):
        response = admin_client.get(url("fieldgroup_changelist"), {"q": "contact"})
        assert list(response.context["cl"].result_list) == [group]
        response = admin_client.get(url("fieldgroup_changelist"), {"deleted": "yes"})
        assert list(response.context["cl"].result_list) == []

    def test_add_appends_and_rejects_duplicates(self, admin_client, team, group):
        data = {"company": team["owner"].company_id, "entity": "person", "name": " Extra "}
        admin_client.post(url("fieldgroup_add"), data)
        from app.customfields.models import FieldGroup

        assert [(g.name, g.position) for g in FieldGroup.objects.all()] == [
            ("Contact", 0),
            ("Extra", 1),
        ]
        response = admin_client.post(url("fieldgroup_add"), {**data, "name": "contact"})
        assert response.status_code == 200
        assert FieldGroup.objects.count() == 2

    def test_soft_delete_ungroups_and_restore(self, admin_client, team, group):
        from app.customfields.models import FieldGroup

        f = services.create_field(
            actor=team["owner"], entity="person", name="S", field_type="text", group_id=group.pk
        )
        action(admin_client, "fieldgroup", "soft_delete_selected", [group])
        assert not FieldGroup.objects.exists()
        f.refresh_from_db()
        assert f.group_id is None
        action(admin_client, "fieldgroup", "restore_selected", [group])
        assert FieldGroup.objects.get().position == 0
