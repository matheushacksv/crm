import pytest
from django.contrib import admin
from django.urls import reverse

from app.common.tests.admin_helpers import inline_data
from app.people import services
from app.people.admin import PersonAdmin
from app.people.models import Person

pytestmark = pytest.mark.django_db


@pytest.fixture
def person(team) -> Person:
    return services.create_person(
        actor=team["owner"],
        name="ana souza",
        cpf="52998224725",
        phones=[{"number": "11999998888"}],
        emails=[{"email": "ana@example.com"}],
    )


def url(name, *args):
    return reverse(f"admin:people_person_{name}", args=args)


def action(client, name, objs):
    return client.post(
        url("changelist"),
        {"action": name, "_selected_action": [o.pk for o in objs]},
        follow=True,
    )


def no_inlines():
    return inline_data("phones", [], 0) | inline_data("emails", [], 0)


def test_registration():
    assert isinstance(admin.site._registry[Person], PersonAdmin)


def test_pages_load(admin_client, person):
    for name, args in [("changelist", ()), ("add", ()), ("change", (person.pk,))]:
        assert admin_client.get(url(name, *args)).status_code == 200, name


@pytest.mark.parametrize(
    "term", ["Ana", "52998224725", "+5511999998888", "ana@example.com", "Acme"]
)
def test_search(admin_client, person, term):
    response = admin_client.get(url("changelist"), {"q": term})
    assert list(response.context["cl"].result_list) == [person]


def test_deleted_filter_and_hard_delete(admin_client, team, person):
    services.delete_person(actor=team["owner"], person_id=person.pk)
    response = admin_client.get(url("changelist"), {"deleted": "yes"})
    assert list(response.context["cl"].result_list) == [person]
    assert admin_client.get(url("delete", person.pk)).status_code == 403


def test_soft_delete_and_restore(admin_client, person):
    action(admin_client, "soft_delete_selected", [person])
    assert not Person.objects.exists()
    action(admin_client, "restore_selected", [person])
    assert Person.objects.count() == 1


def test_restore_conflict_is_reported(admin_client, team, person):
    services.delete_person(actor=team["owner"], person_id=person.pk)
    services.create_person(actor=team["owner"], name="n", cpf="52998224725")
    response = action(admin_client, "restore_selected", [person])
    assert "CPF already exists" in response.content.decode()


def test_add_person_with_owner(admin_client, team):
    data = {
        "company": team["owner"].company_id,
        "name": "bia lima",
        "cpf": "",
        "owner": team["admin"].user_id,
    } | no_inlines()
    assert admin_client.post(url("add"), data).status_code == 302
    p = Person.objects.get(name="Bia Lima")
    assert p.owner == team["admin"].user
    assert p.first_name == "Bia"


def test_duplicate_cpf_rejected_by_form(admin_client, person):
    data = {"company": person.company_id, "name": "x", "cpf": "52998224725"} | no_inlines()
    assert admin_client.post(url("add"), data).status_code == 200
    assert Person.objects.count() == 1


def test_tags_and_contacts_are_read_only(admin_client, team, person):
    from app.tags.services import create_tag

    tag = create_tag(actor=team["owner"], name="VIP")
    services.update_person(actor=team["owner"], person_id=person.pk, tag_ids=[tag.pk])
    page = admin_client.get(url("change", person.pk)).content.decode()
    assert "VIP" in page
    assert PersonAdmin(Person, admin.site).tag_names(Person.objects.get(pk=person.pk)) == "VIP"
    inline = PersonAdmin.inlines[0](Person, admin.site)
    assert not inline.has_add_permission(None)
    assert not inline.has_change_permission(None)
    assert not inline.has_delete_permission(None)
