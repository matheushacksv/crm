import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from app.corporations.models import (
    BrazilianState,
    Corporation,
    CorporationEmail,
    CorporationPhone,
)
from app.people.models import Person, PersonPhone

pytestmark = pytest.mark.django_db

CNPJ = "11222333000181"


def test_str_and_states(company):
    corp = Corporation.objects.create(company=company, name="Acme SA", state="SP")
    assert str(corp) == "Acme SA"
    assert len(BrazilianState.values) == 27


def test_cnpj_unique_among_alive(company):
    Corporation.objects.create(company=company, name="A", cnpj=CNPJ)
    with pytest.raises(IntegrityError), transaction.atomic():
        Corporation.objects.create(company=company, name="B", cnpj=CNPJ)


def test_blank_cnpj_repeats_and_deleted_frees(company):
    Corporation.objects.create(company=company, name="A")
    Corporation.objects.create(company=company, name="B")
    c = Corporation.objects.create(company=company, name="C", cnpj=CNPJ)
    c.soft_delete()
    Corporation.objects.create(company=company, name="D", cnpj=CNPJ)


def test_cnpj_validation_error_message(company):
    Corporation.objects.create(company=company, name="A", cnpj=CNPJ)
    with pytest.raises(ValidationError, match="CNPJ already exists"):
        Corporation(company=company, name="B", cnpj=CNPJ).validate_constraints()


def test_contact_constraints_and_str(company):
    corp = Corporation.objects.create(company=company, name="A")
    phone = CorporationPhone.objects.create(
        company=company, corporation=corp, number="+5511999998888"
    )
    email = CorporationEmail.objects.create(company=company, corporation=corp, email="a@b.com")
    assert (str(phone), str(email)) == ("+5511999998888", "a@b.com")
    other = Corporation.objects.create(company=company, name="B")
    with pytest.raises(ValidationError, match="Phone already belongs to another corporation"):
        CorporationPhone(
            company=company, corporation=other, number="+5511999998888"
        ).validate_constraints()
    with pytest.raises(ValidationError, match="E-mail already belongs to another corporation"):
        CorporationEmail(company=company, corporation=other, email="a@b.com").validate_constraints()


def test_phone_may_exist_on_person_and_corporation(company):
    corp = Corporation.objects.create(company=company, name="A")
    person = Person.objects.create(company=company, name="P")
    PersonPhone.objects.create(company=company, person=person, number="+5511999998888")
    CorporationPhone.objects.create(company=company, corporation=corp, number="+5511999998888")
