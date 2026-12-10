"""Admin building blocks shared by the apps with soft-deleted config records."""

from collections.abc import Callable
from typing import Any

from django.contrib import admin, messages

from app.common.exceptions import ServiceError


class DeletedFilter(admin.SimpleListFilter):
    title = "deleted"
    parameter_name = "deleted"

    def lookups(self, request, model_admin):
        return [("no", "Alive"), ("yes", "Deleted")]

    def queryset(self, request, queryset):
        if self.value() == "no":
            return queryset.filter(deleted_at__isnull=True)
        if self.value() == "yes":
            return queryset.filter(deleted_at__isnull=False)
        return queryset


class SoftDeleteAdmin(admin.ModelAdmin):
    """Staff see soft-deleted rows; hard delete is disabled. Actions go through
    the app's services, which own the rules."""

    actions = ("soft_delete_selected", "restore_selected")
    exclude = ("owner",)  # config records have no owner
    soft_delete_service: Callable[[Any], None]
    restore_service: Callable[[Any], None]

    def get_queryset(self, request):
        qs = self.model.all_objects.all()
        ordering = self.get_ordering(request)
        return qs.order_by(*ordering) if ordering else qs

    def has_delete_permission(self, request, obj=None):
        return False

    def _apply(self, request, queryset, *, deleted: bool, service) -> int:
        """Run `service` on each matching row; returns how many succeeded."""
        count = 0
        for obj in queryset.filter(deleted_at__isnull=not deleted):
            try:
                service(obj)
            except ServiceError as exc:
                detail = exc.detail if isinstance(exc.detail, str) else "; ".join(exc.detail)
                self.message_user(request, f"{obj}: {detail}", messages.ERROR)
            else:
                count += 1
        return count

    @admin.action(description="Soft delete selected")
    def soft_delete_selected(self, request, queryset):
        count = self._apply(request, queryset, deleted=False, service=self.soft_delete_service)
        self.message_user(request, f"{count} record(s) deleted.")

    @admin.action(description="Restore selected")
    def restore_selected(self, request, queryset):
        count = self._apply(request, queryset, deleted=True, service=self.restore_service)
        self.message_user(request, f"{count} record(s) restored.")
