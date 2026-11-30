from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import DomainError

from .models import Reservation, Table

ACTIVE_RESERVATION_STATUSES = (
    Reservation.Status.BOOKED,
    Reservation.Status.SEATED,
)

RESERVATION_TRANSITIONS: dict[str, set[str]] = {
    Reservation.Status.BOOKED: {
        Reservation.Status.SEATED,
        Reservation.Status.CANCELLED,
        Reservation.Status.NO_SHOW,
    },
    Reservation.Status.SEATED: {
        Reservation.Status.COMPLETED,
    },
    Reservation.Status.COMPLETED: set(),
    Reservation.Status.CANCELLED: set(),
    Reservation.Status.NO_SHOW: set(),
}


def is_within_opening_hours(reserved_for: datetime, reserved_until: datetime) -> bool:
    local_start = timezone.localtime(reserved_for)
    local_end = timezone.localtime(reserved_until)
    open_dt = local_start.replace(
        hour=settings.OPEN_HOUR,
        minute=0,
        second=0,
        microsecond=0,
    )
    if settings.CLOSE_HOUR == 24:
        close_dt = open_dt.replace(hour=0) + timedelta(days=1)
    else:
        close_dt = local_start.replace(
            hour=settings.CLOSE_HOUR,
            minute=0,
            second=0,
            microsecond=0,
        )
    return local_start >= open_dt and local_end <= close_dt


def get_available_tables(
    *,
    reserved_for: datetime,
    party_size: int,
    duration_minutes: int = 90,
):
    reserved_until = reserved_for + timedelta(minutes=duration_minutes)
    if not is_within_opening_hours(reserved_for, reserved_until):
        return Table.objects.none()

    busy_table_ids = Reservation.objects.filter(
        status__in=ACTIVE_RESERVATION_STATUSES,
        reserved_for__lt=reserved_until,
        reserved_until__gt=reserved_for,
    ).values_list("table_id", flat=True)

    return (
        Table.objects.filter(is_active=True, capacity__gte=party_size)
        .exclude(id__in=busy_table_ids)
        .order_by("capacity", "number")
    )


@transaction.atomic
def create_reservation(
    *,
    party_size: int,
    reserved_for: datetime,
    duration_minutes: int = 90,
    customer_name: str,
    customer_phone: str = "",
    special_requests: str = "",
    table: Table | None = None,
    customer=None,
) -> Reservation:
    if party_size <= 0:
        raise DomainError(400, "INVALID_PARTY_SIZE", "Party size must be greater than zero.")
    if duration_minutes <= 0:
        raise DomainError(400, "INVALID_DURATION", "Duration must be greater than zero.")
    if reserved_for <= timezone.now():
        raise DomainError(
            400,
            "PAST_RESERVATION_TIME",
            "Reservation time must be in the future.",
        )

    reserved_until = reserved_for + timedelta(minutes=duration_minutes)
    if not is_within_opening_hours(reserved_for, reserved_until):
        raise DomainError(
            400,
            "OUTSIDE_OPENING_HOURS",
            f"Reservations must start and end within opening hours ({settings.OPEN_HOUR:02d}:00-{settings.CLOSE_HOUR:02d}:00).",
        )

    if table is not None:
        locked_table = Table.objects.select_for_update().get(pk=table.pk)
        if not locked_table.is_active:
            raise DomainError(409, "TABLE_INACTIVE", "Selected table is currently inactive.")
        if party_size > locked_table.capacity:
            raise DomainError(
                400,
                "CAPACITY_EXCEEDED",
                f"Party size ({party_size}) exceeds table capacity ({locked_table.capacity}).",
            )
        has_overlap = Reservation.objects.filter(
            table=locked_table,
            status__in=ACTIVE_RESERVATION_STATUSES,
            reserved_for__lt=reserved_until,
            reserved_until__gt=reserved_for,
        ).exists()
        if has_overlap:
            raise DomainError(
                409,
                "TABLE_UNAVAILABLE",
                "Selected table is already reserved for the requested time window.",
            )
        target_table = locked_table
    else:
        candidates = list(
            Table.objects.select_for_update()
            .filter(is_active=True, capacity__gte=party_size)
            .order_by("capacity", "number")
        )
        busy_ids = set(
            Reservation.objects.filter(
                table__in=candidates,
                status__in=ACTIVE_RESERVATION_STATUSES,
                reserved_for__lt=reserved_until,
                reserved_until__gt=reserved_for,
            ).values_list("table_id", flat=True)
        )
        target_table = next((t for t in candidates if t.id not in busy_ids), None)
        if target_table is None:
            raise DomainError(
                409,
                "NO_AVAILABLE_TABLE",
                "No available table fits the requested party size and time window.",
            )

    return Reservation.objects.create(
        table=target_table,
        customer=customer if getattr(customer, "is_authenticated", False) else None,
        customer_name=customer_name,
        customer_phone=customer_phone,
        party_size=party_size,
        reserved_for=reserved_for,
        duration_minutes=duration_minutes,
        reserved_until=reserved_until,
        status=Reservation.Status.BOOKED,
        special_requests=special_requests,
    )


@transaction.atomic
def transition_reservation(*, reservation_id: int, target_status: str) -> Reservation:
    reservation = (
        Reservation.objects.select_for_update()
        .select_related("table", "customer")
        .get(pk=reservation_id)
    )
    allowed = RESERVATION_TRANSITIONS.get(reservation.status, set())
    if target_status not in allowed:
        raise DomainError(
            409,
            "INVALID_STATUS_TRANSITION",
            f"Cannot transition reservation from '{reservation.status}' to '{target_status}'.",
        )
    reservation.status = target_status
    reservation.save(update_fields=["status", "updated_at"])
    return reservation
