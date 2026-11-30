from datetime import timedelta

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class Table(TimeStampedModel):
    class Location(models.TextChoices):
        INDOOR = "indoor", "Indoor"
        OUTDOOR = "outdoor", "Outdoor"
        PATIO = "patio", "Patio"

    number = models.PositiveIntegerField(unique=True)
    capacity = models.PositiveIntegerField()
    location = models.CharField(
        max_length=20,
        choices=Location.choices,
        default=Location.INDOOR,
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(number__gt=0),
                name="table_number_gt_0",
            ),
            models.CheckConstraint(
                condition=models.Q(capacity__gt=0),
                name="table_capacity_gt_0",
            ),
        ]

    def __str__(self) -> str:
        return f"Table #{self.number} ({self.capacity} seats, {self.location})"


class Reservation(TimeStampedModel):
    class Status(models.TextChoices):
        BOOKED = "booked", "Booked"
        SEATED = "seated", "Seated"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        NO_SHOW = "no_show", "No Show"

    table = models.ForeignKey(
        Table,
        on_delete=models.PROTECT,
        related_name="reservations",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reservations",
    )
    customer_name = models.CharField(max_length=150)
    customer_phone = models.CharField(max_length=30, blank=True)
    party_size = models.PositiveIntegerField()
    reserved_for = models.DateTimeField(db_index=True)
    duration_minutes = models.PositiveIntegerField(default=90)
    reserved_until = models.DateTimeField(db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.BOOKED,
        db_index=True,
    )
    special_requests = models.TextField(blank=True)

    class Meta:
        ordering = ["-reserved_for", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(party_size__gt=0),
                name="reservation_party_size_gt_0",
            ),
            models.CheckConstraint(
                condition=models.Q(duration_minutes__gt=0),
                name="reservation_duration_gt_0",
            ),
            models.CheckConstraint(
                condition=models.Q(reserved_until__gt=models.F("reserved_for")),
                name="reservation_until_gt_for",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.reserved_for and self.duration_minutes:
            self.reserved_until = self.reserved_for + timedelta(minutes=self.duration_minutes)
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                fields_set = set(update_fields)
                if "reserved_for" in fields_set or "duration_minutes" in fields_set:
                    fields_set.add("reserved_until")
                    kwargs["update_fields"] = list(fields_set)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Reservation #{self.pk} - Table {self.table.number} @ {self.reserved_for}"
