from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserChangeForm
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.utils import timezone

from app.accounts import services
from app.accounts.models import User
from app.common.exceptions import ServiceError
from app.companies.admin import UserMembershipInline
from app.companies.models import Role


class AdminUserChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User
        fields = "__all__"

    def clean_is_active(self):
        is_active = self.cleaned_data["is_active"]
        if self.instance.pk and self.instance.is_active and not is_active:
            try:
                services.ensure_can_deactivate(self.instance)
            except ServiceError as exc:
                raise ValidationError(str(exc)) from exc
        return is_active


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = AdminUserChangeForm
    ordering = ("email",)
    list_display = ("email", "name", "companies_count", "is_active", "is_staff", "joined_at")
    list_filter = ("is_active", "is_staff", "is_superuser", "joined_at")
    search_fields = ("email", "name")
    readonly_fields = ("joined_at", "last_login", "deactivated_at")
    filter_horizontal = ("groups", "user_permissions")
    date_hierarchy = "joined_at"
    inlines = (UserMembershipInline,)
    actions = ("deactivate_users", "reactivate_users")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("name",)}),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Dates", {"fields": ("joined_at", "last_login", "deactivated_at")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "name", "password1", "password2"),
            },
        ),
    )

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(_companies_count=Count("memberships", distinct=True))
        )

    @admin.display(description="companies", ordering="_companies_count")
    def companies_count(self, obj):
        return obj._companies_count

    def get_inlines(self, request, obj):
        return self.inlines if obj else ()

    def save_model(self, request, obj, form, change):
        if change and "is_active" in form.changed_data:
            obj.deactivated_at = None if obj.is_active else timezone.now()
        super().save_model(request, obj, form, change)

    # Hard delete would strand a company without an owner. Bulk deletes are
    # refused as a whole too, via MembershipAdmin.has_delete_permission.
    def has_delete_permission(self, request, obj=None):
        if obj is not None and self._owns_active_company(obj):
            return False
        return super().has_delete_permission(request, obj)

    @staticmethod
    def _owns_active_company(user) -> bool:
        return user.memberships.filter(role=Role.OWNER, company__is_active=True).exists()

    @admin.action(description="Deactivate selected users")
    def deactivate_users(self, request, queryset):
        done, failed = 0, []
        for user in queryset.filter(is_active=True):
            try:
                services.deactivate_user(user)
                done += 1
            except ServiceError:
                failed.append(user.email)
        if done:
            self.message_user(request, f"{done} user(s) deactivated.")
        if failed:
            self.message_user(
                request,
                f"Not deactivated (own an active company): {', '.join(failed)}",
                messages.WARNING,
            )

    @admin.action(description="Reactivate selected users")
    def reactivate_users(self, request, queryset):
        count = 0
        for user in queryset.filter(is_active=False):
            services.reactivate_user(user)
            count += 1
        self.message_user(request, f"{count} user(s) reactivated.")
