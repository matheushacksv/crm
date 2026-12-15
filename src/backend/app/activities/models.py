from django.db import models
from django.db.models.functions import Lower

from app.companies.tenancy import TenantModel


class Icon(models.TextChoices):
    # Keys only: the frontend maps them to Lucide icons.
    PHONE = "phone", "Phone"
    USERS = "users", "Users"
    SQUARE_CHECK = "square-check", "Square check"
    FLAG = "flag", "Flag"
    MAIL = "mail", "Mail"
    MESSAGE_CIRCLE = "message-circle", "Message circle"
    UTENSILS = "utensils", "Utensils"
    VIDEO = "video", "Video"
    MAP_PIN = "map-pin", "Map pin"


class Priority(models.TextChoices):
    LOW = "low", "Low"
    MEDIUM = "medium", "Medium"
    HIGH = "high", "High"


class ReminderMinutes(models.IntegerChoices):
    HOUR = 60, "1 hour before"
    HALF_HOUR = 30, "30 minutes before"
    QUARTER = 15, "15 minutes before"
    TEN = 10, "10 minutes before"
    FIVE = 5, "5 minutes before"


class ActivityType(TenantModel):
    """A kind of activity (call, meeting...) configured per company."""

    name = models.CharField(max_length=50)
    icon = models.CharField(max_length=20, choices=Icon)
    position = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)  # deactivated, never deleted

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(
                "company",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="unique_alive_activity_type_name_per_company",
                violation_error_message="An activity type with this name already exists.",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Activity(TenantModel):
    type = models.ForeignKey(ActivityType, on_delete=models.PROTECT, related_name="activities")
    subject = models.CharField(max_length=255)
    due_date = models.DateField()
    due_time = models.TimeField(null=True, blank=True)  # null = all-day
    duration = models.PositiveIntegerField(null=True, blank=True)  # minutes
    deal = models.ForeignKey("deals.Deal", on_delete=models.PROTECT, related_name="activities")
    person = models.ForeignKey(
        "people.Person",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="activities",
    )
    corporation = models.ForeignKey(
        "corporations.Corporation",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="activities",
    )
    participants = models.ManyToManyField(
        "people.Person", blank=True, related_name="participating_activities"
    )
    note = models.TextField(blank=True)
    priority = models.CharField(max_length=6, choices=Priority, blank=True, default="")
    location = models.CharField(max_length=255, blank=True)  # an address or a meeting link
    reminder_minutes = models.PositiveSmallIntegerField(
        null=True, blank=True, choices=ReminderMinutes
    )
    # The next moment the reminder rings (null = nothing to ring); a snooze moves it.
    remind_at = models.DateTimeField(null=True, blank=True)
    done = models.BooleanField(default=False)
    done_at = models.DateTimeField(null=True, blank=True)
    pinned_at = models.DateTimeField(null=True, blank=True)  # shared "Foco"; newest first

    class Meta:
        verbose_name_plural = "activities"
        ordering = ["done", "due_date", models.F("due_time").asc(nulls_first=True), "pk"]
        indexes = [
            models.Index(
                fields=["owner", "remind_at"],
                condition=models.Q(remind_at__isnull=False),
                name="activity_owner_remind_at",
            ),
        ]

    def __str__(self) -> str:
        return self.subject
