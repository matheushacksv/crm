from collections.abc import Callable
from typing import Any

from django import forms
from django.contrib import admin, messages
from django.db.models import Count, Q
from django.forms.models import BaseInlineFormSet

from app.common.exceptions import ServiceError
from app.pipelines import services
from app.pipelines.models import Pipeline, Stage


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
    the pipelines services, which own the rules."""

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


class StageInlineFormSet(BaseInlineFormSet):
    def _construct_form(self, i, **kwargs):
        form = super()._construct_form(i, **kwargs)  # type: ignore[misc]  # stubs lack this private API
        # `company` isn't editable here: inherit it from the pipeline so tenant
        # validation (TenantModel.clean) passes.
        form.instance.company_id = self.instance.company_id
        return form


class StageInline(admin.TabularInline):
    model = Stage
    formset = StageInlineFormSet
    fields = ("name", "position", "probability", "rotting_days")
    ordering = ("position", "pk")
    can_delete = False
    extra = 0  # the default manager already hides soft-deleted stages


class PipelineForm(forms.ModelForm):
    class Meta:
        model = Pipeline
        fields = ("company", "name")

    def _get_validation_exclusions(self):
        # `deleted_at` isn't editable, but the unique-name constraint is
        # conditional on it: keep it checked so duplicates show as a form error.
        exclusions = super()._get_validation_exclusions()  # type: ignore[misc]  # private API, no stubs
        return exclusions - {"deleted_at"}


@admin.register(Pipeline)
class PipelineAdmin(SoftDeleteAdmin):
    list_display = ("name", "company", "stages_count", "created_at", "deleted_at")
    search_fields = ("name", "company__name")
    list_filter = ("company", DeletedFilter)
    list_select_related = ("company",)
    readonly_fields = ("created_at", "updated_at", "deleted_at")
    form = PipelineForm
    inlines = (StageInline,)
    soft_delete_service = staticmethod(services.soft_delete_pipeline)
    restore_service = staticmethod(services.restore_pipeline)

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(_stages_count=Count("stages", filter=Q(stages__deleted_at__isnull=True)))
        )

    @admin.display(description="stages", ordering="_stages_count")
    def stages_count(self, obj):
        return obj._stages_count


@admin.register(Stage)
class StageAdmin(SoftDeleteAdmin):
    list_display = (
        "name",
        "pipeline",
        "company",
        "position",
        "probability",
        "rotting_days",
        "deleted_at",
    )
    search_fields = ("name", "pipeline__name", "company__name")
    list_filter = ("company", DeletedFilter)
    list_select_related = ("pipeline", "company")
    readonly_fields = ("created_at", "updated_at", "deleted_at")
    soft_delete_service = staticmethod(services.soft_delete_stage)
    restore_service = staticmethod(services.restore_stage)
