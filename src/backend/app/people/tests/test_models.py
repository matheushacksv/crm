import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from app.people.models import Person

pytestmark = pytest.mark.django_db


def test_save_derives_names(company):
    p = Person.objects.create(company=company, name="maria DA silva")
    assert (p.name, p.first_name, p.last_name) == ("Maria da Silva", "Maria", "da Silva")
    assert str(p) == "Maria da Silva"


def test_cpf_unique_among_alive(company):
    Person.objects.create(company=company, name="A", cpf="52998224725")
    with pytest.raises(IntegrityError), transaction.atomic():
        Person.objects.create(company=company, name="B", cpf="52998224725")


def test_blank_cpf_repeats_and_deleted_frees(company):
    Person.objects.create(company=company, name="A")
    Person.objects.create(company=company, name="B")
    a = Person.objects.create(company=company, name="C", cpf="52998224725")
    a.soft_delete()
    Person.objects.create(company=company, name="D", cpf="52998224725")


def test_cpf_validation_error_message(company):
    Person.objects.create(company=company, name="A", cpf="52998224725")
    with pytest.raises(ValidationError, match="CPF already exists"):
        Person(company=company, name="B", cpf="52998224725").validate_constraints()
