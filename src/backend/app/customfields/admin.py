from django import forms
from django.contrib import admin, messages
from django.forms.models import BaseInlineFormSet

from app.common.admin import DeletedFilter, SoftDeleteAdmin
from app.common.exceptions import ServiceError
from app.customfields import services
from app.customfields.models import (
    OPTION_TYPES,
    FieldDefinition,
    FieldGroup,
    FieldOption,
    StandardDealField,
)


class OptionInlineFormSet(BaseInlineFormSet):
    def _construct_form(self, i, **kwargs):
        form = super()._construct_form(i, **kwargs)  # type: ignore[misc]  # stubs lack this private API
        # `company` isn't editable here: inherit it from the field so tenant
        # validation (TenantModel.clean) passes.
        form.instance.company_id = self.instance.company_id
        return form

    def desired_options(self) -> list[dict]:
        """The options as submitted, ordered by their position field."""
        rows = [
            (form.cleaned_data.get("position") or 0, form)
            for form in self.forms
            if form.cleaned_data.get("label") and not form.cleaned_data.get("DELETE")
        ]
        rows.sort(key=lambda row: row[0])  # stable: ties keep page order
        return [{"id": form.instance.pk, "label": form.cleaned_data["label"]} for _, form in rows]

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        try:
            services.validate_option_list(self.instance.field_type, self.desired_options())
        except ServiceError as exc:
            detail = exc.detail if isinstance(exc.detail, str) else "; ".join(exc.detail)
            raise forms.ValidationError(detail) from None


class OptionInline(admin.TabularInline):
    model = FieldOption
    formset = OptionInlineFormSet
    fields = ("label", "position")
    ordering = ("position", "pk")
    can_delete = False
    extra = 0  # the default manager already hides soft-deleted options


def _check_rule(form: forms.ModelForm, data: dict, company_id, entity) -> None:
    """Important / required stages go through the same rule as the API."""
    if "stages" not in data or not (company_id and entity):
        return
    all_stages = bool(data.get("all_stages"))
    try:
        services.validate_rule(
            company_id=company_id,
            entity=entity,
            is_important=bool(data.get("is_important")),
            is_required=bool(data.get("is_required")),
            all_stages=all_stages,
            stages=list(data["stages"]),
        )
    except ServiceError as exc:
        form.add_error(None, exc.detail)
        return
    if all_stages:  # "all stages" stores no explicit set
        data["stages"] = data["stages"].none()


class FieldDefinitionForm(forms.ModelForm):
    class Meta:
        model = FieldDefinition
        fields = (
            "company",
            "entity",
            "name",
            "field_type",
            "is_important",
            "is_required",
            "all_stages",
            "stages",
        )

    def clean_name(self):
        return self.cleaned_data["name"].strip()

    def clean(self):
        data = super().clean() or {}
        # Company/entity are read-only on change: fall back to the instance.
        company_id = (data.get("company") and data["company"].pk) or self.instance.company_id
        entity = data.get("entity") or self.instance.entity
        name = data.get("name")
        if (
            name
            and company_id
            and entity
            and services.name_taken(company_id, entity, name, exclude_id=self.instance.pk)
        ):
            self.add_error("name", services.DUPLICATE_NAME)
        _check_rule(self, data, company_id, entity)
        return data


@admin.register(FieldDefinition)
class FieldDefinitionAdmin(SoftDeleteAdmin):
    list_display = (
        "name",
        "key",
        "entity",
        "field_type",
        "company",
        "is_important",
        "position",
        "deleted_at",
    )
    search_fields = ("name", "key", "company__name")
    list_filter = ("company", "entity", "field_type", DeletedFilter)
    list_select_related = ("company",)
    form = FieldDefinitionForm
    inlines = (OptionInline,)
    soft_delete_service = staticmethod(services.soft_delete_field)
    restore_service = staticmethod(services.restore_field)

    def get_readonly_fields(self, request, obj=None):
        base = ("key", "created_at", "updated_at", "deleted_at")
        # Identity of a field never changes: values are stored under its key.
        return (*base, "company", "entity", "field_type") if obj else base

    def save_model(self, request, obj, form, change):
        if not change:
            services.prepare_new_field(obj)
        super().save_model(request, obj, form, change)

    def save_formset(self, request, form, formset, change):
        # The only inline is the options one; it goes through the service, which owns
        # the rules (and can swap labels).
        formset.new_objects = formset.changed_objects = formset.deleted_objects = []
        field = form.instance
        if field.field_type in OPTION_TYPES:
            try:
                services.set_options(field, formset.desired_options())
            except ServiceError as exc:
                detail = exc.detail if isinstance(exc.detail, str) else "; ".join(exc.detail)
                self.message_user(request, detail, messages.ERROR)


class FieldOptionForm(forms.ModelForm):
    class Meta:
        model = FieldOption
        fields = ("label", "position")

    def clean_label(self):
        label = self.cleaned_data["label"].strip()
        taken = FieldOption.objects.filter(field_id=self.instance.field_id, label__iexact=label)
        if taken.exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("An option with this label already exists.")
        return label


@admin.register(FieldOption)
class FieldOptionAdmin(SoftDeleteAdmin):
    """Options are created from the field's inline; here they can be edited,
    soft-deleted and restored."""

    list_display = ("label", "field", "company", "position", "deleted_at")
    search_fields = ("label", "field__name", "company__name")
    list_filter = ("company", "field__entity", DeletedFilter)
    list_select_related = ("field", "company")
    form = FieldOptionForm
    readonly_fields = ("company", "field", "created_at", "updated_at", "deleted_at")
    soft_delete_service = staticmethod(services.soft_delete_option)
    restore_service = staticmethod(services.restore_option)

    def has_add_permission(self, request):
        return False


class StandardDealFieldForm(forms.ModelForm):
    class Meta:
        model = StandardDealField
        fields = ("company", "key", "is_important", "is_required", "all_stages", "stages")

    def clean(self):
        data = super().clean() or {}
        company = data.get("company")
        _check_rule(self, data, (company and company.pk) or self.instance.company_id, "deal")
        return data


@admin.register(StandardDealField)
class StandardDealFieldAdmin(admin.ModelAdmin):
    list_display = ("key", "company", "is_important", "updated_at")
    search_fields = ("key", "company__name")
    list_filter = ("company", "key", "is_important")
    list_select_related = ("company",)
    form = StandardDealFieldForm

    def get_readonly_fields(self, request, obj=None):
        base = ("created_at", "updated_at", "deleted_at")
        return (*base, "company", "key") if obj else base


class FieldGroupForm(forms.ModelForm):
    class Meta:
        model = FieldGroup
        fields = ("company", "entity", "name")

    def clean_name(self):
        return self.cleaned_data["name"].strip()

    def clean(self):
        data = super().clean() or {}
        company_id = (data.get("company") and data["company"].pk) or self.instance.company_id
        entity = data.get("entity") or self.instance.entity
        name = data.get("name")
        if (
            name
            and company_id
            and entity
            and services.group_name_taken(company_id, entity, name, exclude_id=self.instance.pk)
        ):
            self.add_error("name", services.DUPLICATE_GROUP)
        return data


@admin.register(FieldGroup)
class FieldGroupAdmin(SoftDeleteAdmin):
    list_display = ("name", "entity", "company", "position", "deleted_at")
    search_fields = ("name", "company__name")
    list_filter = ("company", "entity", DeletedFilter)
    list_select_related = ("company",)
    form = FieldGroupForm
    soft_delete_service = staticmethod(services.soft_delete_group)
    restore_service = staticmethod(services.restore_group)

    def get_readonly_fields(self, request, obj=None):
        base = ("position", "created_at", "updated_at", "deleted_at")
        return (*base, "company", "entity") if obj else base

    def save_model(self, request, obj, form, change):
        if not change:
            services.prepare_new_group(obj)
        super().save_model(request, obj, form, change)
