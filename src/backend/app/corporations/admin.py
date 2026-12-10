from django import forms
from django.contrib import admin
from django.db.models import Count, Q

from app.corporations import services
from app.corporations.models import Corporation, CorporationEmail, CorporationPhone
from app.people.admin import SYSTEM_FIELDS, ReadOnlyInline
from app.pipelines.admin import DeletedFilter, SoftDeleteAdmin


class CorporationForm(forms.ModelForm):
    class Meta:
        model = Corporation
        fields = (
            "company",
            "name",
            "cnpj",
            "website",
            "segment",
            "zip_code",
            "street",
            "number",
            "complement",
            "neighborhood",
            "city",
            "state",
            "owner",
        )

    def _get_validation_exclusions(self):
        # Keep `deleted_at` checked: the unique-CNPJ constraint is conditional on it.
        exclusions = super()._get_validation_exclusions()  # type: ignore[misc]  # private API, no stubs
        return exclusions - {"deleted_at"}


class PhoneInline(ReadOnlyInline):
    model = CorporationPhone


class EmailInline(ReadOnlyInline):
    model = CorporationEmail


@admin.register(Corporation)
class CorporationAdmin(SoftDeleteAdmin):
    exclude = ()  # type: ignore[assignment]  # corporations have an owner (base hides it)
    list_display = (
        "name",
        "cnpj",
        "city",
        "state",
        "owner",
        "company",
        "people_count",
        "created_at",
        "deleted_at",
    )
    search_fields = ("name", "cnpj", "phones__number", "emails__email", "company__name")
    list_filter = ("company", "state", DeletedFilter)
    list_select_related = ("company", "owner")
    readonly_fields = ("created_at", "updated_at", "deleted_at", "tag_names", *SYSTEM_FIELDS)
    form = CorporationForm
    inlines = (PhoneInline, EmailInline)
    soft_delete_service = staticmethod(services.soft_delete_corporation)
    restore_service = staticmethod(services.restore_corporation)

    def get_queryset(self, request):
        people = Count("people", filter=Q(people__deleted_at__isnull=True), distinct=True)
        return super().get_queryset(request).annotate(_people_count=people)

    @admin.display(description="people", ordering="_people_count")
    def people_count(self, obj):
        return obj._people_count

    # Read-only: the admin can't check that tags belong to the corporation's company.
    @admin.display(description="tags")
    def tag_names(self, obj):
        return ", ".join(t.name for t in obj.tags.all())
