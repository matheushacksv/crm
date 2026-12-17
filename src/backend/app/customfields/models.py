from django.db import models
from django.db.models.functions import Lower

from app.companies.tenancy import TenantModel


class FieldEntity(models.TextChoices):
    PERSON = "person"
    CORPORATION = "corporation"
    DEAL = "deal"


class FieldType(models.TextChoices):
    TEXT = "text"
    LONG_TEXT = "long_text"
    NUMBER = "number"
    MONEY = "money"
    DATE = "date"
    BOOLEAN = "boolean"
    SINGLE_OPTION = "single_option"
    MULTIPLE_OPTIONS = "multiple_options"
    USER = "user"


OPTION_TYPES = {FieldType.SINGLE_OPTION, FieldType.MULTIPLE_OPTIONS}


class FieldGroup(TenantModel):
    """A named block of custom fields of one entity. Only custom fields go in
    groups. Services keep positions of alive groups contiguous (0..n-1) per entity."""

    entity = models.CharField(max_length=20, choices=FieldEntity.choices)
    name = models.CharField(max_length=100)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["entity", "position", "pk"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "company",
                "entity",
                condition=models.Q(deleted_at__isnull=True),
                name="unique_alive_field_group_name_per_company_entity",
                violation_error_message="A group with this name already exists.",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class FieldDefinition(TenantModel):
    """A company-defined extra field on people, corporations or deals.

    Values are stored in a JSONB `custom_fields` column of the entity, keyed by
    `key`. The key is generated once and never changes or gets reused.
    """

    entity = models.CharField(max_length=20, choices=FieldEntity.choices)
    name = models.CharField(max_length=100)
    key = models.SlugField(max_length=50, editable=False)
    field_type = models.CharField(max_length=20, choices=FieldType.choices)
    # Deal fields only: `is_important` shows it at the top of the deal page; `stages`
    # (unless `all_stages`) is where it appears; `is_required` blocks entering a stage
    # where it appears while empty (see `services.missing_required_fields`).
    is_important = models.BooleanField(default=False)
    is_required = models.BooleanField(default=False)
    all_stages = models.BooleanField(default=True)
    stages = models.ManyToManyField("pipelines.Stage", blank=True, related_name="+")
    # null = ungrouped. Same company and entity (checked by the services).
    group = models.ForeignKey(
        FieldGroup, null=True, blank=True, on_delete=models.SET_NULL, related_name="fields"
    )
    # Services keep positions of alive fields contiguous (0..n-1) per entity.
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["entity", "position", "pk"]
        constraints = [
            # Over ALL rows, deleted included: stored values of a deleted field
            # must never be reinterpreted by a new field with the same key.
            models.UniqueConstraint(
                fields=["company", "entity", "key"],
                name="unique_field_key_per_company_entity",
                violation_error_message="A field with this key already exists.",
            ),
            models.UniqueConstraint(
                Lower("name"),
                "company",
                "entity",
                condition=models.Q(deleted_at__isnull=True),
                name="unique_alive_field_name_per_company_entity",
                violation_error_message="A field with this name already exists.",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class FieldOption(TenantModel):
    field = models.ForeignKey(FieldDefinition, on_delete=models.CASCADE, related_name="options")
    label = models.CharField(max_length=100)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["field", "position", "pk"]
        constraints = [
            models.UniqueConstraint(
                Lower("label"),
                "field",
                condition=models.Q(deleted_at__isnull=True),
                name="unique_alive_option_label_per_field",
                violation_error_message="An option with this label already exists.",
            ),
        ]

    def __str__(self) -> str:
        return self.label


class StandardDealFieldKey(models.TextChoices):
    VALUE = "value"
    PERSON = "person"
    CORPORATION = "corporation"
    OWNER = "owner"
    TAGS = "tags"


class StandardDealField(TenantModel):
    """Important / required settings of a built-in deal field (always shown; `stages`
    only says where it is required). Rows are created lazily on first save; a missing
    row means "not important, not required"."""

    key = models.CharField(max_length=20, choices=StandardDealFieldKey.choices)
    is_important = models.BooleanField(default=False)
    is_required = models.BooleanField(default=False)
    all_stages = models.BooleanField(default=True)
    stages = models.ManyToManyField("pipelines.Stage", blank=True, related_name="+")

    class Meta:
        ordering = ["company", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "key"],
                name="unique_standard_deal_field_per_company",
                violation_error_message="This field already has settings.",
            ),
        ]

    def __str__(self) -> str:
        return self.key
