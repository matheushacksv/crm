from django.db import models
from django.db.models.functions import Lower

from app.companies.tenancy import TenantModel


class TagEntity(models.TextChoices):
    PERSON = "person", "Person"
    CORPORATION = "corporation", "Corporation"
    DEAL = "deal", "Deal"


class Tag(TenantModel):
    """A colored label that CRM records can be tagged with."""

    name = models.CharField(max_length=50)
    color = models.CharField(max_length=7, default="#808080")  # hex #RRGGBB
    # Each entity has its own tags; a tag never changes entity once created.
    entity = models.CharField(max_length=20, choices=TagEntity, default=TagEntity.PERSON)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "company",
                "entity",
                condition=models.Q(deleted_at__isnull=True),
                name="unique_alive_tag_name_per_company_entity",
                violation_error_message="A tag with this name already exists.",
            ),
        ]

    def __str__(self) -> str:
        return self.name
