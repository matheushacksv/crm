"""Shared-schema multi-tenancy primitives.

Every CRM model inherits `TenantModel`. Services must read tenant data only
through `Model.objects.for_tenant(actor)` / `get_for_tenant(...)`, where `actor`
is the requester's `Membership` resolved by `companies.services.get_membership`.
"""

from collections.abc import Collection
from datetime import datetime
from typing import Any, Self, TypeVar
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.fetch_modes import FetchMode
from django.utils import timezone

from app.common.exceptions import NotFound
from app.companies.models import Company, Membership

T = TypeVar("T", bound="TenantModel")


class TenantQuerySet(models.QuerySet[T]):
    def for_company(self, company: Company | UUID) -> Self:
        company_id = company.pk if isinstance(company, Company) else company
        return self.filter(company_id=company_id)

    def for_tenant(self, actor: Membership) -> Self:
        return self.filter(company_id=actor.company_id)

    def alive(self) -> Self:
        return self.filter(deleted_at__isnull=True)

    def deleted(self) -> Self:
        return self.filter(deleted_at__isnull=False)

    def soft_delete(self) -> int:
        """Mark every row in the queryset as deleted; returns the row count."""
        return self.update(deleted_at=timezone.now())


class TenantManager(models.Manager[T]):
    """Default manager: soft-deleted rows are hidden."""

    def get_queryset(self) -> TenantQuerySet[T]:
        return TenantQuerySet(self.model, using=self._db).alive()

    def for_company(self, company: Company | UUID) -> TenantQuerySet[T]:
        return self.get_queryset().for_company(company)

    def for_tenant(self, actor: Membership) -> TenantQuerySet[T]:
        return self.get_queryset().for_tenant(actor)


class TenantModel(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # Nullable on purpose: the record survives when the user account is deleted.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    company_id: UUID
    owner_id: int | None

    objects = TenantManager()  # alive rows only
    all_objects = TenantQuerySet.as_manager()  # includes soft-deleted rows

    class Meta:
        abstract = True

    def save(self, *args, **kwargs) -> None:
        self.validate_tenant()
        super().save(*args, **kwargs)
        self._loaded_owner_id = self.owner_id

    def clean(self) -> None:
        super().clean()
        self.validate_tenant()

    @classmethod
    def from_db(
        cls,
        db: str | None,
        field_names: Collection[str],
        values: Collection[Any],
        *,
        fetch_mode: FetchMode | None = None,
    ) -> Self:
        instance = super().from_db(db, field_names, values, fetch_mode=fetch_mode)
        instance._loaded_owner_id = instance.__dict__.get("owner_id")
        return instance

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    def soft_delete(self) -> None:
        self._set_deleted_at(timezone.now())

    def restore(self) -> None:
        self._set_deleted_at(None)

    def _set_deleted_at(self, value: datetime | None) -> None:
        # Direct UPDATE: deleting/restoring must not re-run validation (the owner
        # may have left the company since the record was created).
        now = timezone.now()
        type(self).all_objects.filter(pk=self.pk).update(deleted_at=value, updated_at=now)
        self.deleted_at = value
        self.updated_at = now

    def owner_changed(self) -> bool:
        """New record, or owner reassigned since it was loaded/saved."""
        if self._state.adding:
            return True
        return self.owner_id != getattr(self, "_loaded_owner_id", None)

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
        contact belongs to a different tenant) and owners outside the company."""
        errors = {
            name: "Belongs to a different company."
            for name, obj in self.tenant_relations()
            if obj.company_id != self.company_id
        }
        # Only on create / reassignment: a member who leaves keeps their old
        # records editable until someone reassigns them.
        if (
            self.owner_id is not None
            and self.owner_changed()
            and not Membership.objects.filter(
                company_id=self.company_id, user_id=self.owner_id
            ).exists()
        ):
            errors["owner"] = "Owner must be a member of this company."
        if errors:
            raise ValidationError(errors)


def get_for_tenant[M: TenantModel](model: type[M], actor: Membership, pk) -> M:
    """Fetch one record of the actor's company or raise NotFound (never leaks
    whether the id exists in another tenant)."""
    obj = model.objects.for_tenant(actor).filter(pk=pk).first()
    if obj is None:
        raise NotFound(f"{str(model._meta.verbose_name).capitalize()} not found.")
    return obj
