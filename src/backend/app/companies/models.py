import uuid
from typing import Any

from django.conf import settings
from django.db import models


class Role(models.TextChoices):
    OWNER = "owner", "Owner"
    ADMIN = "admin", "Admin"
    MEMBER = "member", "Member"


MANAGER_ROLES = frozenset({Role.OWNER, Role.ADMIN})

# Strict hierarchy: a member can only manage members ranked strictly below.
ROLE_RANK = {Role.MEMBER: 1, Role.ADMIN: 2, Role.OWNER: 3}


def default_deal_card() -> dict[str, list[str]]:
    """Which deal fields show on the funnel cards and in their tooltip (display order)."""
    return {
        "card": ["tags", "contact", "owner"],
        "tooltip": ["tags", "value", "contact", "owner", "stage_time"],
    }


def default_deal_sidebar() -> dict[str, Any]:
    """Layout of the deal page's left column: section order and per-section field order/hidden."""
    return {"sections": [], "fields": {}}


class CompanyQuerySet(models.QuerySet["Company"]):
    def active(self) -> "CompanyQuerySet":
        return self.filter(is_active=True)


class Company(models.Model):
    """Tenant: every CRM record belongs to exactly one company."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=150)
    is_active = models.BooleanField(default=True)
    deal_card = models.JSONField(default=default_deal_card)
    deal_sidebar = models.JSONField(default=default_deal_sidebar)
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="Membership",
        related_name="companies",
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CompanyQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "companies"

    def __str__(self) -> str:
        return self.name


class MembershipQuerySet(models.QuerySet["Membership"]):
    def active(self) -> "MembershipQuerySet":
        return self.filter(company__is_active=True, user__is_active=True)


class Membership(models.Model):
    """Links a user to a company (tenant) with a role scoped to that company."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = MembershipQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "company"],
                name="unique_user_company_membership",
                violation_error_message="This user is already a member of this company.",
            ),
            models.UniqueConstraint(
                fields=["company"],
                condition=models.Q(role=Role.OWNER),
                name="unique_owner_per_company",
                violation_error_message="This company already has an owner.",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.company} ({self.role})"

    @property
    def can_manage(self) -> bool:
        return self.role in MANAGER_ROLES

    @property
    def is_owner(self) -> bool:
        return self.role == Role.OWNER

    @property
    def rank(self) -> int:
        return ROLE_RANK[Role(self.role)]

    def outranks(self, other: "Membership") -> bool:
        return self.rank > other.rank

    def can_assign(self, role: Role) -> bool:
        """Ownership is never assigned directly, only transferred."""
        return role != Role.OWNER and self.rank > ROLE_RANK[role]
