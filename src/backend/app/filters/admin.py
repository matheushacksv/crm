from django.contrib import admin

from app.common.admin import DeletedFilter, SoftDeleteAdmin
from app.filters import services
from app.filters.models import SavedFilter


@admin.register(SavedFilter)
class SavedFilterAdmin(SoftDeleteAdmin):
    list_display = ("name", "company", "visibility", "scope", "owner", "created_at", "deleted_at")
    search_fields = ("name", "company__name", "owner__email")
    list_filter = ("visibility", "scope", "company", DeletedFilter)
    list_select_related = ("company", "owner")
    # Conditions are validated by the service on create/update; not editable as raw JSON.
    readonly_fields = ("conditions", "created_at", "updated_at", "deleted_at")
    soft_delete_service = staticmethod(services.soft_delete_filter)
    restore_service = staticmethod(services.restore_filter)

    def get_exclude(self, request, obj=None):
        return None  # unlike config records, the creator (owner) is meaningful here
