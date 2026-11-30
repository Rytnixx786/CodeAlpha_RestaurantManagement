from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.tables.models import Reservation, Table

from .factories import ReservationFactory, TableFactory, future_dining_slot


@pytest.mark.django_db
def test_table_permissions_and_availability_endpoint(
    api_client, customer_client, staff_client, manager_client
):
    t2 = TableFactory(number=1, capacity=2, location=Table.Location.INDOOR)
    t4 = TableFactory(number=2, capacity=4, location=Table.Location.PATIO)
    t6 = TableFactory(number=3, capacity=6, location=Table.Location.OUTDOOR)
    TableFactory(number=4, capacity=6, is_active=False)

    assert customer_client.get("/api/tables/").status_code == 403
    assert staff_client.get("/api/tables/").status_code == 200
    assert (
        staff_client.post("/api/tables/", {"number": 5, "capacity": 4}, format="json").status_code
        == 403
    )
    assert (
        manager_client.post(
            "/api/tables/",
            {"number": 5, "capacity": 8, "location": "indoor"},
            format="json",
        ).status_code
        == 201
    )

    slot = future_dining_slot(days_ahead=2, hour=18, minute=0)
    # Book t4 from 18:00 to 19:30
    ReservationFactory(table=t4, party_size=4, reserved_for=slot, duration_minutes=90)
    # Cancelled reservation on t6 at same time must NOT block t6
    ReservationFactory(
        table=t6,
        party_size=4,
        reserved_for=slot,
        duration_minutes=90,
        status=Reservation.Status.CANCELLED,
    )

    # Query availability at 18:30 for party_size=3 -> t2 too small, t4 busy, t6 & #5 available
    query_dt = (slot + timedelta(minutes=30)).isoformat()
    avail = api_client.get(
        "/api/tables/availability/",
        {"datetime": query_dt, "party_size": 3, "duration": 90},
    )
    assert avail.status_code == 200
    numbers = [t["number"] for t in avail.json()]
    assert t2.number not in numbers
    assert t4.number not in numbers
    assert t6.number in numbers

    # Back-to-back query starting right at 19:30 -> t4 IS available!
    adjacent_dt = (slot + timedelta(minutes=90)).isoformat()
    avail_adj = api_client.get(
        "/api/tables/availability/",
        {"datetime": adjacent_dt, "party_size": 4, "duration": 90},
    )
    assert avail_adj.status_code == 200
    assert t4.number in [t["number"] for t in avail_adj.json()]


@pytest.mark.django_db
def test_reservation_auto_assign_overlap_back_to_back_and_hours(api_client, customer_client):
    TableFactory(number=1, capacity=2)
    t4 = TableFactory(number=2, capacity=4)
    t8 = TableFactory(number=3, capacity=8)

    slot = future_dining_slot(days_ahead=3, hour=18, minute=0)

    # Auto-assign party_size=3 -> picks smallest fitting table (t4, capacity 4, not t8)
    r1 = customer_client.post(
        "/api/reservations/",
        {
            "customer_name": "Samira Khan",
            "customer_phone": "+15551111",
            "party_size": 3,
            "reserved_for": slot.isoformat(),
            "duration_minutes": 90,
        },
        format="json",
    )
    assert r1.status_code == 201
    assert r1.json()["table"] == t4.id

    # Explicit double-booking on t4 overlapping (18:30-20:00) -> 409
    overlap = api_client.post(
        "/api/reservations/",
        {
            "table": t4.id,
            "customer_name": "Guest Two",
            "customer_phone": "+15552222",
            "party_size": 4,
            "reserved_for": (slot + timedelta(minutes=30)).isoformat(),
            "duration_minutes": 90,
        },
        format="json",
    )
    assert overlap.status_code == 409
    assert overlap.json()["error"]["code"] == "TABLE_UNAVAILABLE"

    # Second auto-assign for party_size=4 at same time -> picks t8
    r2 = api_client.post(
        "/api/reservations/",
        {
            "customer_name": "Guest Three",
            "customer_phone": "+15553333",
            "party_size": 4,
            "reserved_for": slot.isoformat(),
            "duration_minutes": 90,
        },
        format="json",
    )
    assert r2.status_code == 201
    assert r2.json()["table"] == t8.id

    # Third auto-assign for party_size=4 at same time -> none left -> 409
    none_left = api_client.post(
        "/api/reservations/",
        {
            "customer_name": "Guest Four",
            "customer_phone": "+15554444",
            "party_size": 4,
            "reserved_for": slot.isoformat(),
            "duration_minutes": 90,
        },
        format="json",
    )
    assert none_left.status_code == 409
    assert none_left.json()["error"]["code"] == "NO_AVAILABLE_TABLE"

    # Adjacent back-to-back reservation on t4 starting at 19:30 -> 201!
    back_to_back = customer_client.post(
        "/api/reservations/",
        {
            "table": t4.id,
            "customer_name": "Samira Khan",
            "customer_phone": "+15551111",
            "party_size": 4,
            "reserved_for": (slot + timedelta(minutes=90)).isoformat(),
            "duration_minutes": 90,
        },
        format="json",
    )
    assert back_to_back.status_code == 201

    # Capacity exceeded -> 400
    too_big = customer_client.post(
        "/api/reservations/",
        {
            "table": t4.id,
            "customer_name": "Crowd",
            "party_size": 6,
            "reserved_for": future_dining_slot(days_ahead=4, hour=14).isoformat(),
        },
        format="json",
    )
    assert too_big.status_code == 400

    # Past time -> 400
    past_slot = timezone.now() - timedelta(hours=2)
    past_res = customer_client.post(
        "/api/reservations/",
        {
            "customer_name": "Time Traveler",
            "party_size": 2,
            "reserved_for": past_slot.isoformat(),
        },
        format="json",
    )
    assert past_res.status_code == 400

    # Outside opening hours (08:00 AM < OPEN_HOUR=10, and 22:00 + 90m = 23:30 > CLOSE_HOUR=23) -> 400
    early = future_dining_slot(days_ahead=4, hour=8, minute=0)
    late = future_dining_slot(days_ahead=4, hour=22, minute=0)
    assert (
        customer_client.post(
            "/api/reservations/",
            {"customer_name": "Early Bird", "party_size": 2, "reserved_for": early.isoformat()},
            format="json",
        ).status_code
        == 400
    )
    assert (
        customer_client.post(
            "/api/reservations/",
            {
                "customer_name": "Night Owl",
                "party_size": 2,
                "reserved_for": late.isoformat(),
                "duration_minutes": 90,
            },
            format="json",
        ).status_code
        == 400
    )


@pytest.mark.django_db
def test_reservation_visibility_and_state_transitions(
    customer_user, other_customer_user, customer_client, staff_client
):
    own_res = ReservationFactory(customer=customer_user, status=Reservation.Status.BOOKED)
    other_res = ReservationFactory(customer=other_customer_user, status=Reservation.Status.BOOKED)
    staff_res = ReservationFactory(customer=other_customer_user, status=Reservation.Status.BOOKED)

    # Customer sees only own reservations
    cust_list = customer_client.get("/api/reservations/")
    assert cust_list.status_code == 200
    assert [r["id"] for r in cust_list.json()["results"]] == [own_res.id]

    # Staff sees all reservations and can filter by status/date
    staff_list = staff_client.get("/api/reservations/")
    assert staff_list.json()["count"] == 3

    # Customer can cancel own reservation, cannot cancel someone else's, cannot seat
    assert customer_client.post(f"/api/reservations/{own_res.id}/seat/").status_code == 403
    other_client = APIClient()
    other_client.force_authenticate(user=customer_user)
    assert other_client.post(f"/api/reservations/{other_res.id}/cancel/").status_code in (403, 404)

    cancelled = customer_client.post(f"/api/reservations/{own_res.id}/cancel/")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == Reservation.Status.CANCELLED

    # Cancelling again -> 409 INVALID_STATUS_TRANSITION
    assert customer_client.post(f"/api/reservations/{own_res.id}/cancel/").status_code == 409

    # Staff transitions: booked -> seat -> complete, and booked -> no-show
    seated = staff_client.post(f"/api/reservations/{other_res.id}/seat/")
    assert seated.status_code == 200
    assert seated.json()["status"] == Reservation.Status.SEATED

    completed = staff_client.post(f"/api/reservations/{other_res.id}/complete/")
    assert completed.status_code == 200
    assert completed.json()["status"] == Reservation.Status.COMPLETED

    no_show = staff_client.post(f"/api/reservations/{staff_res.id}/no-show/")
    assert no_show.status_code == 200
    assert no_show.json()["status"] == Reservation.Status.NO_SHOW
