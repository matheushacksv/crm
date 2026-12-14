from django import forms
from django.contrib import admin

from app.activities import services
from app.activities.models import Activity, ActivityType
from app.common.admin import DeletedFilter, SoftDeleteAdmin


class ActivityTypeForm(forms.ModelForm):
    class Meta:
        model = ActivityType
        fields = ("company", "name", "icon", "position", "is_active")

    def _get_validation_exclusions(self):
        # The unique-name constraint is conditional on `deleted_at` (not editable):
        # keep it checked so duplicates show as a form error.
        exclusions = super()._get_validation_exclusions()  # type: ignore[misc]  # private API, no stubs
        return exclusions - {"deleted_at"}


@admin.register(ActivityType)
class ActivityTypeAdmin(admin.ModelAdmin):
    exclude = ("owner",)  # config records have no owner
    list_display = ("name", "icon", "position", "is_active", "company")
    search_fields = ("name", "company__name")
    list_filter = ("company", "is_active")
    list_select_related = ("company",)
    readonly_fields = ("created_at", "updated_at", "deleted_at")
    form = ActivityTypeForm

    def has_delete_permission(self, request, obj=None):
        return False  # deactivate instead


class ActivityForm(forms.ModelForm):
    # Only what touches neither the counters nor the owner's reminder; the rest via the API.
    class Meta:
        model = Activity
        fields = ("subject", "note", "priority", "location")


@admin.register(Activity)
class ActivityAdmin(SoftDeleteAdmin):
    exclude = ()  # type: ignore[assignment]  # activities have an owner (base hides it)
    list_display = (
        "subject",
        "type",
        "due_date",
        "due_time",
        "done",
        "deal",
        "owner",
        "company",
        "deleted_at",
    )
    search_fields = ("subject", "deal__name", "person__name", "corporation__name", "company__name")
    list_filter = ("company", "done", "type", DeletedFilter)
    list_select_related = ("company", "type", "deal", "person", "corporation", "owner")
    readonly_fields = (
        "company",
        "owner",
        "type",
        "due_date",
        "due_time",
        "duration",
        "deal",
        "person",
        "corporation",
        "participant_names",
        "reminder_minutes",
        "remind_at",
        "done",
        "done_at",
        "pinned_at",
        "created_at",
        "updated_at",
        "deleted_at",
    )
    form = ActivityForm
    soft_delete_service = staticmethod(services.soft_delete_activity)
    restore_service = staticmethod(services.restore_activity)

    # Created through the API, which enforces the rules.
    def has_add_permission(self, request):
        return False

    @admin.display(description="participants")
    def participant_names(self, obj):
        return ", ".join(p.name for p in obj.participants.all())
