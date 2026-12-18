from django import forms
from django.contrib import admin

from app.common.metrics import ActivityFields
from app.deals import services
from app.deals.models import Deal, LostReason
from app.pipelines.admin import DeletedFilter, SoftDeleteAdmin

ACTIVITY_FIELDS = tuple(f.name for f in ActivityFields._meta.fields)


class DealForm(forms.ModelForm):
    class Meta:
        model = Deal
        fields = ("name", "value", "owner")


@admin.register(Deal)
class DealAdmin(SoftDeleteAdmin):
    exclude = ()  # type: ignore[assignment]  # deals have an owner (base hides it)
    list_display = (
        "name",
        "value",
        "status",
        "pipeline",
        "stage",
        "person",
        "corporation",
        "owner",
        "company",
        "created_at",
        "deleted_at",
    )
    search_fields = ("name", "person__name", "corporation__name", "company__name")
    list_filter = ("company", "status", DeletedFilter)
    list_select_related = ("company", "owner", "pipeline", "stage", "person", "corporation")
    readonly_fields = (
        "company",
        "pipeline",
        "stage",
        "currency",
        "status",
        "lost_reason",
        "lost_reason_detail",
        "lost_note",
        "person",
        "corporation",
        "tag_names",
        "won_at",
        "lost_at",
        "closed_at",
        "stage_changed_at",
        "created_at",
        "updated_at",
        "deleted_at",
        *ACTIVITY_FIELDS,
    )
    form = DealForm
    soft_delete_service = staticmethod(services.soft_delete_deal)
    restore_service = staticmethod(services.restore_deal)

    # Created through the API, which enforces the rules.
    def has_add_permission(self, request):
        return False

    # Read-only: the admin can't check that tags belong to the deal's company.
    @admin.display(description="tags")
    def tag_names(self, obj):
        return ", ".join(t.name for t in obj.tags.all())


@admin.register(LostReason)
class LostReasonAdmin(admin.ModelAdmin):
    exclude = ("owner",)  # config records have no owner
    list_display = ("name", "position", "company")
    search_fields = ("name", "company__name")
    list_filter = ("company",)
    list_select_related = ("company",)
    readonly_fields = ("created_at", "updated_at", "deleted_at")

    def has_delete_permission(self, request, obj=None):
        return False  # removing reasons comes with the settings page, through a service
