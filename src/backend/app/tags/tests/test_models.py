import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from app.companies.models import Company
from app.tags.models import Tag

pytestmark = pytest.mark.django_db


def test_str_and_defaults(company):
    tag = Tag.objects.create(company=company, name="VIP")
    assert str(tag) == "VIP"
    assert tag.color == "#808080"
    assert tag.owner is None


def test_alive_name_is_unique_case_insensitively(company):
    Tag.objects.create(company=company, name="VIP")
    with pytest.raises(IntegrityError), transaction.atomic():
        Tag.objects.create(company=company, name="vip")


def test_validation_message(company):
    Tag.objects.create(company=company, name="VIP")
    with pytest.raises(ValidationError) as exc:
        Tag(company=company, name="vip").full_clean()
    assert "A tag with this name already exists." in str(exc.value)


def test_other_company_and_deleted_names_can_be_reused(company):
    tag = Tag.objects.create(company=company, name="VIP")
    Tag.objects.create(company=Company.objects.create(name="Globex"), name="VIP")
    tag.soft_delete()
    Tag.objects.create(company=company, name="VIP")


def test_ordering(company):
    Tag.objects.create(company=company, name="b")
    Tag.objects.create(company=company, name="a")
    assert [t.name for t in Tag.objects.all()] == ["a", "b"]
