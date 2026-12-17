from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db.models import Count, OuterRef, Subquery
from django.forms.models import BaseInlineFormSet

from app.activities.services import create_default_activity_types
from app.common.exceptions import Conflict
from app.companies import services
from app.companies.models import Company, Membership, Role
from app.deals.services import create_default_lost_reasons
from app.pipelines.services import create_default_pipeline

OWNER_LOCKED = (
    "The account owner can only be changed by transferring ownership on the company page."
)


def _alive_forms(formset):
    return [f for f in formset.forms if f.cleaned_data and not f.cleaned_data.get("DELETE")]


def _owner_was_changed(form) -> bool:
    """True when a saved owner membership is being demoted or deleted."""
    if form.instance.pk is None or form.initial.get("role") != Role.OWNER:
        return False
    return bool(form.cleaned_data.get("DELETE")) or form.cleaned_data.get("role") != Role.OWNER


class MembershipRulesForm(forms.ModelForm):
    """Enforces the per-user company limits (see `services.ensure_membership_allowed`)."""

    def clean(self):
        cleaned = super().clean() or {}
        if cleaned.get("DELETE") or (self.instance.pk and not self.has_changed()):
            return cleaned
        user_id = cleaned["user"].pk if cleaned.get("user") else self.instance.user_id
        company_id = cleaned["company"].pk if cleaned.get("company") else self.instance.company_id
        # company_id is None on the company add page (unsaved parent): nothing to exclude.
        if self.errors or user_id is None or not cleaned.get("role"):
            return cleaned  # a field error is already reported
        try:
            services.ensure_membership_allowed(user_id, company_id, cleaned["role"])
        except Conflict as exc:
            raise ValidationError(exc.detail) from exc
        return cleaned


# ---------- Company page: memberships inline (ownership is transferred here) ----------


class CompanyMembershipForm(MembershipRulesForm):
    class Meta:
        model = Membership
        fields = ("user", "role")

    def validate_constraints(self):
        # The single-owner rule is checked across the whole formset instead, so an
        # ownership transfer (demote A + promote B) can be saved in one submit.
        exclude = self._get_validation_exclusions() | {"role"}  # type: ignore[attr-defined]
        try:
            self.instance.validate_constraints(exclude=exclude)
        except ValidationError as exc:
            self._update_errors(exc)  # type: ignore[attr-defined]


class CompanyMembershipFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        alive = _alive_forms(self)
        owners = sum(f.cleaned_data["role"] == Role.OWNER for f in alive)
        if alive and owners != 1:
            raise ValidationError("A company with members must have exactly one owner.")


class CompanyMembershipInline(admin.TabularInline):
    model = Membership
    form = CompanyMembershipForm
    formset = CompanyMembershipFormSet
    fields = ("user", "role", "created_at")
    readonly_fields = ("created_at",)
    autocomplete_fields = ("user",)
    extra = 0
    verbose_name = "member"
    verbose_name_plural = "members"


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "owner_email", "members_count", "is_active", "created_at")
    list_filter = ("is_active", "created_at")
    search_fields = ("name", "=id", "memberships__user__email")
    readonly_fields = ("id", "deal_card", "deal_sidebar", "created_at", "updated_at")
    fields = ("id", "name", "is_active", "deal_card", "deal_sidebar", "created_at", "updated_at")
    date_hierarchy = "created_at"
    inlines = (CompanyMembershipInline,)
    actions = ("deactivate_companies", "reactivate_companies")

    def get_queryset(self, request):
        owner_email = Membership.objects.filter(company=OuterRef("pk"), role=Role.OWNER).values(
            "user__email"
        )[:1]
        return (
            super()
            .get_queryset(request)
            .annotate(
                _members_count=Count("memberships", distinct=True),
                _owner_email=Subquery(owner_email),
            )
        )

    @admin.display(description="owner", ordering="_owner_email")
    def owner_email(self, obj):
        return obj._owner_email or "—"

    @admin.display(description="members", ordering="_members_count")
    def members_count(self, obj):
        return obj._members_count

    def has_delete_permission(self, request, obj=None):
        # Hard delete would cascade over the tenant's whole CRM: soft delete only.
        return False

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change:
            create_default_pipeline(obj)
            create_default_activity_types(obj)
            create_default_lost_reasons(obj)

    def save_formset(self, request, form, formset, change):
        instances = formset.save(commit=False)
        for obj in formset.deleted_objects:
            obj.delete()
        # Demotions first: the DB allows a single owner per company at any time.
        for obj in sorted(instances, key=lambda m: m.role == Role.OWNER):
            obj.save()
        formset.save_m2m()

    @admin.action(description="Deactivate selected companies (soft delete)")
    def deactivate_companies(self, request, queryset):
        for company in queryset:
            services.set_company_active(company, active=False)
        self.message_user(request, f"{queryset.count()} company(ies) deactivated.")

    @admin.action(description="Reactivate selected companies")
    def reactivate_companies(self, request, queryset):
        for company in queryset:
            services.set_company_active(company, active=True)
        self.message_user(request, f"{queryset.count()} company(ies) reactivated.")


# ---------- Membership: standalone page and user-page inline ----------


class MembershipForm(MembershipRulesForm):
    class Meta:
        model = Membership
        fields = ("user", "company", "role")

    def clean(self):
        cleaned = super().clean()
        was_owner = self.instance.pk and self.initial.get("role") == Role.OWNER
        if was_owner and cleaned.get("role") != Role.OWNER:
            raise ValidationError(OWNER_LOCKED)
        return cleaned


class UserMembershipForm(MembershipRulesForm):
    class Meta:
        model = Membership
        fields = ("company", "role")


class UserMembershipFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        if any(_owner_was_changed(f) for f in self.forms):
            raise ValidationError(OWNER_LOCKED)


class UserMembershipInline(admin.TabularInline):
    model = Membership
    form = UserMembershipForm
    formset = UserMembershipFormSet
    fields = ("company", "role", "created_at")
    readonly_fields = ("created_at",)
    autocomplete_fields = ("company",)
    extra = 0
    verbose_name = "company membership"
    verbose_name_plural = "company memberships"


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    form = MembershipForm
    list_display = ("user", "company", "role", "created_at")
    list_filter = ("role", "company__is_active")
    search_fields = ("user__email", "company__name")
    autocomplete_fields = ("user", "company")
    list_select_related = ("user", "company")
    readonly_fields = ("created_at",)

    def has_delete_permission(self, request, obj=None):
        # Also consulted for cascades (deleting a user) and bulk deletes, which
        # Django then refuses as a whole: an active company never loses its owner.
        if obj is not None and obj.is_owner and obj.company.is_active:
            return False
        return super().has_delete_permission(request, obj)
