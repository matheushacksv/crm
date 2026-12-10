from django import forms
from django.contrib import admin

from app.pipelines.admin import DeletedFilter, SoftDeleteAdmin
from app.tags import services
from app.tags.models import Tag


class TagForm(forms.ModelForm):
    class Meta:
        model = Tag
        fields = ("company", "entity", "name", "color")

    def _get_validation_exclusions(self):
        # Keep `deleted_at` checked: the unique-name constraint is conditional on it.
        exclusions = super()._get_validation_exclusions()  # type: ignore[misc]  # private API, no stubs
        return exclusions - {"deleted_at"}


@admin.register(Tag)
class TagAdmin(SoftDeleteAdmin):
    list_display = ("name", "entity", "color", "company", "created_at", "deleted_at")
    search_fields = ("name", "company__name")
    list_filter = ("company", "entity", DeletedFilter)
    list_select_related = ("company",)
    readonly_fields = ("created_at", "updated_at", "deleted_at")
    form = TagForm
    soft_delete_service = staticmethod(services.soft_delete_tag)
    restore_service = staticmethod(services.restore_tag)
