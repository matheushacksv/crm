from django.db import models

from app.common.contacts import ContactPoint, EmailType, PhoneType
from app.common.metrics import SystemFields
from app.companies.tenancy import TenantModel
from app.people.names import split_name


class Person(TenantModel, SystemFields):
    name = models.CharField(max_length=255)
    first_name = models.CharField(max_length=255, blank=True, editable=False)  # derived
    last_name = models.CharField(max_length=255, blank=True, editable=False)  # derived
    cpf = models.CharField(max_length=11, blank=True)  # digits only
    tags = models.ManyToManyField("tags.Tag", blank=True, related_name="people")
    custom_fields = models.JSONField(default=dict, blank=True)
    corporation = models.ForeignKey(
        "corporations.Corporation",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="people",
    )

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "people"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "cpf"],
                condition=models.Q(deleted_at__isnull=True) & ~models.Q(cpf=""),
                name="unique_alive_person_cpf_per_company",
                violation_error_message="A person with this CPF already exists.",
            ),
        ]

    def save(self, *args, **kwargs) -> None:
        self.name, self.first_name, self.last_name = split_name(self.name)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class PersonPhone(ContactPoint):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="phones")
    number = models.CharField(max_length=32)
    type = models.CharField(max_length=10, choices=PhoneType, default=PhoneType.MOBILE)

    class Meta(ContactPoint.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["company", "number"],
                condition=models.Q(is_alive=True),
                name="unique_alive_phone_per_company",
                violation_error_message="Phone already belongs to another person.",
            ),
        ]

    def __str__(self) -> str:
        return self.number


class PersonEmail(ContactPoint):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="emails")
    email = models.EmailField(max_length=254)  # stored lowercase
    type = models.CharField(max_length=10, choices=EmailType, default=EmailType.WORK)

    class Meta(ContactPoint.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["company", "email"],
                condition=models.Q(is_alive=True),
                name="unique_alive_email_per_company",
                violation_error_message="E-mail already belongs to another person.",
            ),
        ]

    def __str__(self) -> str:
        return self.email
