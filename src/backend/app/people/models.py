from typing import Any

from django.conf import settings
from django.db import models

from app.companies.tenancy import TenantModel
from app.people.names import split_name


def _count() -> Any:
    return models.PositiveIntegerField(default=0, editable=False)


def _when() -> Any:
    return models.DateTimeField(null=True, blank=True, editable=False)


def _user() -> Any:
    return models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        editable=False,
    )


class Person(TenantModel):
    name = models.CharField(max_length=255)
    first_name = models.CharField(max_length=255, blank=True, editable=False)  # derived
    last_name = models.CharField(max_length=255, blank=True, editable=False)  # derived
    cpf = models.CharField(max_length=11, blank=True)  # digits only
    tags = models.ManyToManyField("tags.Tag", blank=True, related_name="people")

    # System fields maintained by deals/activities/e-mails (not built yet).
    open_deals_count = _count()
    won_deals_count = _count()
    lost_deals_count = _count()
    closed_deals_count = _count()
    activities_count = _count()
    done_activities_count = _count()
    pending_activities_count = _count()
    email_messages_count = _count()
    next_activity_at = _when()
    last_activity_at = _when()
    last_email_received_at = _when()
    last_email_sent_at = _when()
    last_activity_updated_at = _when()
    last_activity_deleted_at = _when()
    last_activity_updated_by = _user()
    last_activity_deleted_by = _user()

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


class PhoneType(models.TextChoices):
    MOBILE = "mobile", "Mobile/WhatsApp"
    WORK = "work", "Work"
    HOME = "home", "Home"
    OTHER = "other", "Other"


class EmailType(models.TextChoices):
    WORK = "work", "Work"
    PERSONAL = "personal", "Personal"
    OTHER = "other", "Other"


class PersonPhone(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="phones")
    number = models.CharField(max_length=32, db_index=True)
    type = models.CharField(max_length=10, choices=PhoneType, default=PhoneType.MOBILE)
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_primary", "pk"]

    def __str__(self) -> str:
        return self.number


class PersonEmail(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="emails")
    email = models.EmailField(max_length=254, db_index=True)  # stored lowercase
    type = models.CharField(max_length=10, choices=EmailType, default=EmailType.WORK)
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_primary", "pk"]

    def __str__(self) -> str:
        return self.email
