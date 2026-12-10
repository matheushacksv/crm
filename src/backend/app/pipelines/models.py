from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from app.companies.tenancy import TenantModel


class Pipeline(TenantModel):
    """A sales pipeline: an ordered list of stages that deals move through."""

    name = models.CharField(max_length=100)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "name"],
                condition=models.Q(deleted_at__isnull=True),
                name="unique_alive_pipeline_name_per_company",
                violation_error_message="A pipeline with this name already exists.",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Stage(TenantModel):
    pipeline = models.ForeignKey(Pipeline, on_delete=models.CASCADE, related_name="stages")
    name = models.CharField(max_length=100)
    # Services keep positions of alive stages contiguous (0..n-1).
    position = models.PositiveIntegerField(default=0)
    probability = models.PositiveSmallIntegerField(
        default=100, validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    # Days without activity before a deal is considered rotting; null = never.
    rotting_days = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["pipeline", "position", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(probability__lte=100), name="stage_probability_lte_100"
            ),
        ]

    def __str__(self) -> str:
        return self.name
