"""Shared-schema multi-tenancy primitives.

Every CRM model inherits `TenantModel`. Services must read tenant data only
through `Model.objects.for_tenant(actor)` / `get_for_tenant(...)`, where `actor`
is the requester's `Membership` resolved by `companies.services.get_membership`.
"""

from typing import Self, TypeVar
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import models

from app.common.exceptions import NotFound
from app.companies.models import Company, Membership

T = TypeVar("T", bound="TenantModel")


class TenantQuerySet(models.QuerySet[T]):
    def for_company(self, company: Company | UUID) -> Self:
        company_id = company.pk if isinstance(company, Company) else company
        return self.filter(company_id=company_id)

    def for_tenant(self, actor: Membership) -> Self:
        return self.filter(company_id=actor.company_id)


class TenantModel(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    company_id: UUID

    objects = TenantQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs) -> None:
        self.validate_tenant()
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        self.validate_tenant()

    def tenant_relations(self) -> list[tuple[str, "TenantModel"]]:
        """Loaded FK targets that are themselves tenant-scoped."""
        related = []
        for field in self._meta.concrete_fields:
            if not field.is_relation or field.name == "company":
                continue
            target = field.related_model
            if not (isinstance(target, type) and issubclass(target, TenantModel)):
                continue
            if getattr(self, field.attname) is None:
                continue
            related.append((field.name, getattr(self, field.name)))
        return related

    def validate_tenant(self) -> None:
        """Forbid pointing at another company's record (e.g. a deal whose
        contact belongs to a different tenant)."""
        errors = {
            name: "Belongs to a different company."
            for name, obj in self.tenant_relations()
            if obj.company_id != self.company_id
        }
        if errors:
            raise ValidationError(errors)


def get_for_tenant[M: TenantModel](model: type[M], actor: Membership, pk) -> M:
    """Fetch one record of the actor's company or raise NotFound (never leaks
    whether the id exists in another tenant)."""
    obj = model.objects.for_tenant(actor).filter(pk=pk).first()
    if obj is None:
        raise NotFound(f"{str(model._meta.verbose_name).capitalize()} not found.")
    return obj
