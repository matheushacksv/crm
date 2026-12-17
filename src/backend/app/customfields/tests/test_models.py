import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from app.companies.models import Company
from app.customfields.models import OPTION_TYPES, FieldDefinition, FieldOption, FieldType

pytestmark = pytest.mark.django_db


def make_field(company, **extra) -> FieldDefinition:
    data = {"entity": "person", "name": "Source", "key": "source", "field_type": "text"}
    return FieldDefinition.objects.create(company=company, **{**data, **extra})


@pytest.fixture
def other_company(db) -> Company:
    return Company.objects.create(name="Globex")


def test_option_types():
    assert {FieldType.SINGLE_OPTION, FieldType.MULTIPLE_OPTIONS} == OPTION_TYPES


def test_str_and_defaults(company):
    field = make_field(company)
    option = FieldOption.objects.create(company=company, field=field, label="Web")
    assert (str(field), str(option)) == ("Source", "Web")
    assert (field.is_important, field.position, option.position) == (False, 0, 0)


def test_key_is_unique_even_against_a_deleted_row(company):
    field = make_field(company)
    field.soft_delete()
    with pytest.raises(IntegrityError), transaction.atomic():
        make_field(company, name="Another")


def test_key_may_repeat_across_entities_and_companies(company, other_company):
    make_field(company)
    make_field(company, entity="deal")
    make_field(other_company)


def test_alive_name_is_unique_case_insensitively(company, other_company):
    make_field(company)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_field(company, key="other", name="SOURCE")
    make_field(company, key="other", name="Source", entity="deal")
    make_field(other_company, key="other", name="Source")


def test_deleted_name_can_be_reused(company):
    make_field(company).soft_delete()
    make_field(company, key="source_2")


def test_alive_option_label_is_unique_per_field(company):
    field = make_field(company, field_type="single_option")
    other = make_field(company, name="Other", key="other", field_type="single_option")
    FieldOption.objects.create(company=company, field=field, label="Web")
    with pytest.raises(IntegrityError), transaction.atomic():
        FieldOption.objects.create(company=company, field=field, label="web")
    FieldOption.objects.create(company=company, field=other, label="Web")


def test_option_of_another_company_field_is_rejected(company, other_company):
    field = make_field(company)
    with pytest.raises(ValidationError) as exc:
        FieldOption.objects.create(company=other_company, field=field, label="Leak")
    assert "field" in exc.value.message_dict
    assert not FieldOption.all_objects.exists()


def test_key_is_not_editable():
    assert FieldDefinition._meta.get_field("key").editable is False


def test_group_name_unique_alive_case_insensitively(company, other_company):
    from app.customfields.models import FieldGroup

    FieldGroup.objects.create(company=company, entity="person", name="Contact")
    with pytest.raises(IntegrityError), transaction.atomic():
        FieldGroup.objects.create(company=company, entity="person", name="CONTACT")
    FieldGroup.objects.create(company=company, entity="deal", name="Contact")
    FieldGroup.objects.create(company=other_company, entity="person", name="Contact")
    FieldGroup.objects.get(company=company, entity="person").soft_delete()
    FieldGroup.objects.create(company=company, entity="person", name="Contact")


def test_field_group_of_another_company_is_rejected(company, other_company):
    from app.customfields.models import FieldGroup

    group = FieldGroup.objects.create(company=other_company, entity="person", name="X")
    with pytest.raises(ValidationError):
        make_field(company, group=group)


def test_group_str_and_field_relation(company):
    from app.customfields.models import FieldGroup

    group = FieldGroup.objects.create(company=company, entity="person", name="Contact")
    field = make_field(company, group=group)
    assert str(group) == "Contact"
    assert list(group.fields.all()) == [field]
