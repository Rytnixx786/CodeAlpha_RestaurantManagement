from decimal import Decimal

import pytest

from apps.accounts.models import User
from apps.inventory.models import InventoryItem
from apps.orders.models import Order

from .factories import (
    CategoryFactory,
    InventoryItemFactory,
    MenuItemFactory,
    OrderFactory,
    OrderItemFactory,
    RecipeIngredientFactory,
    ReservationFactory,
    TableFactory,
    future_dining_slot,
)


@pytest.mark.django_db
def test_superuser_creation_and_string_representations():
    su = User.objects.create_superuser("root@example.com", "SuperSecret123!")
    assert su.is_superuser is True
    assert su.is_staff is True
    assert su.role == User.Role.ADMIN
    assert "root@example.com" in str(su)

    with pytest.raises(ValueError):
        User.objects.create_user("", "Pass12345!")
    with pytest.raises(ValueError):
        User.objects.create_superuser("bad1@example.com", "Pass12345!", is_staff=False)
    with pytest.raises(ValueError):
        User.objects.create_superuser("bad2@example.com", "Pass12345!", is_superuser=False)


@pytest.mark.django_db
def test_menu_item_unannotated_availability_property_and_category_name_filter(api_client):
    cat = CategoryFactory(name="Desserts")
    cocoa = InventoryItemFactory(name="Cocoa", unit="g", quantity_in_stock=Decimal("50.000"))
    cake = MenuItemFactory(name="Fudge Cake", category=cat, price=Decimal("9.00"))
    RecipeIngredientFactory(
        menu_item=cake, inventory_item=cocoa, quantity_required=Decimal("40.000")
    )

    # Direct ORM instance without .with_availability() annotation
    fresh = cake.__class__.objects.get(pk=cake.pk)
    assert fresh.is_available is True

    cocoa.quantity_in_stock = Decimal("20.000")
    cocoa.save(update_fields=["quantity_in_stock"])
    fresh2 = cake.__class__.objects.get(pk=cake.pk)
    assert fresh2.is_available is False

    inactive = MenuItemFactory(name="Seasonal Tart", category=cat, is_active=False)
    assert inactive.is_available is False

    # Filter menu by category name string (case-insensitive)
    by_name = api_client.get("/api/menu/?category=desserts")
    assert by_name.status_code == 200
    assert by_name.json()["count"] == 2


@pytest.mark.django_db
def test_inventory_metadata_patch_and_validation_errors(manager_client, staff_client):
    salt = InventoryItemFactory(
        name="Sea Salt",
        unit=InventoryItem.Unit.GRAM,
        quantity_in_stock=Decimal("500.000"),
        reorder_level=Decimal("100.000"),
    )
    # PATCH metadata ignores direct quantity_in_stock mutation
    patched = manager_client.patch(
        f"/api/inventory/{salt.id}/",
        {"reorder_level": "150.000", "quantity_in_stock": "9999.000"},
        format="json",
    )
    assert patched.status_code == 200
    salt.refresh_from_db()
    assert salt.reorder_level == Decimal("150.000")
    assert salt.quantity_in_stock == Decimal("500.000")

    # low_stock=false filter
    not_low = staff_client.get("/api/inventory/?low_stock=false")
    assert not_low.status_code == 200
    assert [i["id"] for i in not_low.json()["results"]] == [salt.id]

    # Invalid restock<=0 and adjust==0
    assert (
        manager_client.post(
            f"/api/inventory/{salt.id}/restock/",
            {"quantity": "0"},
            format="json",
        ).status_code
        == 400
    )
    assert (
        manager_client.post(
            f"/api/inventory/{salt.id}/adjust/",
            {"change": "0"},
            format="json",
        ).status_code
        == 400
    )


@pytest.mark.django_db
def test_reservation_guest_validation_and_outside_hours_availability(api_client, customer_client):
    active_table = TableFactory(number=20, capacity=4, is_active=True)
    inactive_table = TableFactory(number=21, capacity=4, is_active=False)
    slot = future_dining_slot(days_ahead=2, hour=19)

    # Guest without customer_name -> 400
    missing_name = api_client.post(
        "/api/reservations/",
        {"party_size": 2, "reserved_for": slot.isoformat()},
        format="json",
    )
    assert missing_name.status_code == 400

    # Authenticated customer omitting customer_name auto-populates from profile
    auto_named = customer_client.post(
        "/api/reservations/",
        {"table": active_table.id, "party_size": 2, "reserved_for": slot.isoformat()},
        format="json",
    )
    assert auto_named.status_code == 201
    assert auto_named.json()["customer_name"] != ""

    # Booking on inactive table -> 409 TABLE_INACTIVE
    inact = customer_client.post(
        "/api/reservations/",
        {"table": inactive_table.id, "party_size": 2, "reserved_for": slot.isoformat()},
        format="json",
    )
    assert inact.status_code == 409
    assert inact.json()["error"]["code"] == "TABLE_INACTIVE"

    # Availability query outside opening hours returns empty list
    closed_slot = future_dining_slot(days_ahead=2, hour=3).isoformat()
    avail = api_client.get(
        "/api/tables/availability/",
        {"datetime": closed_slot, "party_size": 2},
    )
    assert avail.status_code == 200
    assert avail.json() == []


@pytest.mark.django_db
def test_order_edge_cases_and_cancel_via_status_endpoint(customer_client, staff_client):
    tea = InventoryItemFactory(
        name="Loose Leaf Tea", unit="g", quantity_in_stock=Decimal("100.000")
    )
    cup = MenuItemFactory(name="Earl Grey", price=Decimal("4.50"))
    RecipeIngredientFactory(menu_item=cup, inventory_item=tea, quantity_required=Decimal("5.000"))

    t1 = TableFactory(number=31, capacity=4)
    t2 = TableFactory(number=32, capacity=4)
    t_inactive = TableFactory(number=33, capacity=4, is_active=False)
    res_on_t1 = ReservationFactory(table=t1)

    # Mismatched table and reservation -> 400
    mismatch = customer_client.post(
        "/api/orders/",
        {
            "order_type": "dine_in",
            "table": t2.id,
            "reservation": res_on_t1.id,
            "items": [{"menu_item": cup.id, "quantity": 1}],
        },
        format="json",
    )
    assert mismatch.status_code == 400
    assert mismatch.json()["error"]["code"] == "RESERVATION_TABLE_MISMATCH"

    # Inactive table -> 409
    inact = customer_client.post(
        "/api/orders/",
        {
            "order_type": "dine_in",
            "table": t_inactive.id,
            "items": [{"menu_item": cup.id, "quantity": 1}],
        },
        format="json",
    )
    assert inact.status_code == 409

    # Reservation supplied without table auto-attaches reservation's table
    linked = customer_client.post(
        "/api/orders/",
        {
            "order_type": "dine_in",
            "reservation": res_on_t1.id,
            "items": [{"menu_item": cup.id, "quantity": 2}],
        },
        format="json",
    )
    assert linked.status_code == 201
    assert linked.json()["table"] == t1.id

    # Cancel via /status/ {"status": "cancelled"} also restores stock
    oid = linked.json()["id"]
    cancelled = staff_client.post(
        f"/api/orders/{oid}/status/",
        {"status": "cancelled"},
        format="json",
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == Order.Status.CANCELLED
    tea.refresh_from_db()
    assert tea.quantity_in_stock == Decimal("100.000")

    # Factory-built order without prior StockMovement still restores recipe stock on cancel
    synth_order = OrderFactory(status=Order.Status.PENDING)
    OrderItemFactory(order=synth_order, menu_item=cup, quantity=2)
    tea.quantity_in_stock = Decimal("90.000")
    tea.save(update_fields=["quantity_in_stock"])
    c2 = staff_client.post(f"/api/orders/{synth_order.id}/cancel/")
    assert c2.status_code == 200
    tea.refresh_from_db()
    assert tea.quantity_in_stock == Decimal("100.000")


@pytest.mark.django_db
def test_report_validation_and_error_envelopes(api_client, manager_client):
    assert manager_client.get("/api/reports/daily-sales/?date=not-a-date").status_code == 400
    assert manager_client.get("/api/reports/sales-range/?from=bad&to=2026-11-30").status_code == 400
    assert (
        manager_client.get("/api/reports/sales-range/?from=2024-01-01&to=2026-11-30").status_code
        == 400
    )
    assert manager_client.get("/api/reports/top-items/?days=abc").status_code == 400
    assert manager_client.get("/api/reports/top-items/?days=0").status_code == 400

    not_found = api_client.get("/api/menu/999999/")
    assert not_found.status_code == 404
    assert not_found.json()["error"]["code"] == "NOT_FOUND"

    method_err = api_client.delete("/api/health/")
    assert method_err.status_code == 405
    assert method_err.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
