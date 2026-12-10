from django import forms
from django.contrib import admin
from django.db.models import Count, Q
from django.forms.models import BaseInlineFormSet

from app.common.admin import DeletedFilter, SoftDeleteAdmin
from app.pipelines import services
from app.pipelines.models import Pipeline, Stage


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
