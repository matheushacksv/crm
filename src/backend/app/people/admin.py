from django import forms
from django.contrib import admin

from app.people import services
from app.people.models import Person, PersonEmail, PersonPhone
from app.pipelines.admin import DeletedFilter, SoftDeleteAdmin

SYSTEM_FIELDS = (
    "open_deals_count",
    "won_deals_count",
    "lost_deals_count",
    "closed_deals_count",
    "activities_count",
    "done_activities_count",
    "pending_activities_count",
    "email_messages_count",
    "next_activity_at",
    "last_activity_at",
    "last_email_received_at",
    "last_email_sent_at",
    "last_activity_updated_at",
    "last_activity_deleted_at",
    "last_activity_updated_by",
    "last_activity_deleted_by",
)


class PersonForm(forms.ModelForm):
    class Meta:
        model = Person
        fields = ("company", "name", "cpf", "owner")

    def _get_validation_exclusions(self):
        # Keep `deleted_at` checked: the unique-CPF constraint is conditional on it.
        exclusions = super()._get_validation_exclusions()  # type: ignore[misc]  # private API, no stubs
        return exclusions - {"deleted_at"}


class ReadOnlyInline(admin.TabularInline):
    """Phones/e-mails are edited through the services (normalization, duplicates)."""

    extra = 0

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class PhoneInline(ReadOnlyInline):
    model = PersonPhone


class EmailInline(ReadOnlyInline):
    model = PersonEmail


@admin.register(Person)
class PersonAdmin(SoftDeleteAdmin):
    exclude = ()  # type: ignore[assignment]  # people have an owner (base hides it)
    list_display = ("name", "cpf", "owner", "company", "created_at", "deleted_at")
    search_fields = ("name", "cpf", "phones__number", "emails__email", "company__name")
    list_filter = ("company", DeletedFilter)
    list_select_related = ("company", "owner")
    readonly_fields = (
        "created_at",
        "updated_at",
        "deleted_at",
        "first_name",
        "last_name",
        "corporation",
        "tag_names",
        *SYSTEM_FIELDS,
    )
    form = PersonForm
    inlines = (PhoneInline, EmailInline)
    soft_delete_service = staticmethod(services.soft_delete_person)
    restore_service = staticmethod(services.restore_person)

    # Read-only: the admin can't check that tags belong to the person's company.
    @admin.display(description="tags")
    def tag_names(self, obj):
        return ", ".join(t.name for t in obj.tags.all())
