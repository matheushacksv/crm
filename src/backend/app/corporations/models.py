from django.db import models

from app.common.contacts import ContactPoint, EmailType, PhoneType
from app.common.metrics import SystemFields
from app.companies.tenancy import TenantModel


class BrazilianState(models.TextChoices):
    AC = "AC", "Acre"
    AL = "AL", "Alagoas"
    AP = "AP", "Amapá"
    AM = "AM", "Amazonas"
    BA = "BA", "Bahia"
    CE = "CE", "Ceará"
    DF = "DF", "Distrito Federal"
    ES = "ES", "Espírito Santo"
    GO = "GO", "Goiás"
    MA = "MA", "Maranhão"
    MT = "MT", "Mato Grosso"
    MS = "MS", "Mato Grosso do Sul"
    MG = "MG", "Minas Gerais"
    PA = "PA", "Pará"
    PB = "PB", "Paraíba"
    PR = "PR", "Paraná"
    PE = "PE", "Pernambuco"
    PI = "PI", "Piauí"
    RJ = "RJ", "Rio de Janeiro"
    RN = "RN", "Rio Grande do Norte"
    RS = "RS", "Rio Grande do Sul"
    RO = "RO", "Rondônia"
    RR = "RR", "Roraima"
    SC = "SC", "Santa Catarina"
    SP = "SP", "São Paulo"
    SE = "SE", "Sergipe"
    TO = "TO", "Tocantins"


class Corporation(TenantModel, SystemFields):
    """A client company in the CRM (not to be confused with the tenant, `Company`)."""

    name = models.CharField(max_length=255)
    cnpj = models.CharField(max_length=14, blank=True)  # uppercase, no punctuation
    website = models.URLField(max_length=200, blank=True)
    segment = models.CharField(max_length=100, blank=True)
    zip_code = models.CharField(max_length=8, blank=True)
    street = models.CharField(max_length=255, blank=True)
    number = models.CharField(max_length=20, blank=True)
    complement = models.CharField(max_length=100, blank=True)
    neighborhood = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=2, choices=BrazilianState, blank=True)
    tags = models.ManyToManyField("tags.Tag", blank=True, related_name="corporations")
    custom_fields = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "cnpj"],
                condition=models.Q(deleted_at__isnull=True) & ~models.Q(cnpj=""),
                name="unique_alive_corporation_cnpj_per_company",
                violation_error_message="A corporation with this CNPJ already exists.",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class CorporationPhone(ContactPoint):
    corporation = models.ForeignKey(Corporation, on_delete=models.CASCADE, related_name="phones")
    number = models.CharField(max_length=32)
    type = models.CharField(max_length=10, choices=PhoneType, default=PhoneType.MOBILE)

    class Meta(ContactPoint.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["company", "number"],
                condition=models.Q(is_alive=True),
                name="unique_alive_corporation_phone_per_company",
                violation_error_message="Phone already belongs to another corporation.",
            ),
        ]

    def __str__(self) -> str:
        return self.number


class CorporationEmail(ContactPoint):
    corporation = models.ForeignKey(Corporation, on_delete=models.CASCADE, related_name="emails")
    email = models.EmailField(max_length=254)  # stored lowercase
    type = models.CharField(max_length=10, choices=EmailType, default=EmailType.WORK)

    class Meta(ContactPoint.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["company", "email"],
                condition=models.Q(is_alive=True),
                name="unique_alive_corporation_email_per_company",
                violation_error_message="E-mail already belongs to another corporation.",
            ),
        ]

    def __str__(self) -> str:
        return self.email
