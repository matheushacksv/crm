from django.db import models
from django.db.models.functions import Lower

from app.companies.tenancy import TenantModel


class Tag(TenantModel):
    """A colored label that CRM records can be tagged with."""

    name = models.CharField(max_length=50)
    color = models.CharField(max_length=7, default="#808080")  # hex #RRGGBB

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "company",
                condition=models.Q(deleted_at__isnull=True),
                name="unique_alive_tag_name_per_company",
                violation_error_message="A tag with this name already exists.",
            ),
        ]

    def __str__(self) -> str:
        return self.name
