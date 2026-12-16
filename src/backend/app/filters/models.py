from django.db import models

from app.companies.models import Membership
from app.companies.tenancy import TenantModel


class Visibility(models.TextChoices):
    PRIVATE = "private", "Private"
    COMPANY = "company", "Company"


class FilterScope(models.TextChoices):
    FUNNEL = "funnel", "Funnel"
    LIST = "list", "List"


class SavedFilter(TenantModel):
    """A saved deal filter. The creator is `owner`; `conditions` is the deal condition document."""

    name = models.CharField(max_length=100)
    visibility = models.CharField(max_length=20, choices=Visibility, default=Visibility.PRIVATE)
    scope = models.CharField(max_length=10, choices=FilterScope, default=FilterScope.FUNNEL)
    conditions = models.JSONField(default=dict)

    class Meta:
        ordering = ["name"]
        verbose_name = "filter"

    def __str__(self) -> str:
        return self.name


class FilterFavorite(models.Model):
    """A filter key (built-in, `user:<id>` or `saved:<id>`) a member pinned; keys are opaque."""

    membership = models.ForeignKey(
        Membership, on_delete=models.CASCADE, related_name="filter_favorites"
    )
    key = models.CharField(max_length=60)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["membership", "key"], name="unique_favorite_per_member")
        ]

    def __str__(self) -> str:
        return self.key
