from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.inventory.models import StockAlert, StockMovement
from apps.orders.models import Order
from apps.tables.models import Reservation

from .factories import (
    InventoryItemFactory,
    MenuItemFactory,
    RecipeIngredientFactory,
    ReservationFactory,
    TableFactory,
)


@pytest.mark.django_db
def test_place_order_deducts_stock_snapshots_price_and_seats_reservation(
    customer_user, customer_client, manager_client
):
    patty = InventoryItemFactory(
        name="Beef Patty",
        unit="g",
        quantity_in_stock=Decimal("1000.000"),
        reorder_level=Decimal("300.000"),
    )
    bun = InventoryItemFactory(
        name="Brioche Bun",
        unit="pcs",
        quantity_in_stock=Decimal("20.000"),
        reorder_level=Decimal("5.000"),
    )
    burger = MenuItemFactory(name="Classic Burger", price=Decimal("12.00"))
    RecipeIngredientFactory(
        menu_item=burger, inventory_item=patty, quantity_required=Decimal("150.000")
    )
    RecipeIngredientFactory(
        menu_item=burger, inventory_item=bun, quantity_required=Decimal("1.000")
    )

    table = TableFactory(number=10, capacity=4)
    reservation = ReservationFactory(
        table=table,
        customer=customer_user,
        status=Reservation.Status.BOOKED,
    )

    resp = customer_client.post(
        "/api/orders/",
        {
            "order_type": "dine_in",
            "table": table.id,
            "reservation": reservation.id,
            "items": [
                {"menu_item": burger.id, "quantity": 2, "notes": "Medium rare"},
            ],
        },
        format="json",
    )
    assert resp.status_code == 201
    body = resp.json()
    order_id = body["id"]
    assert body["order_number"].startswith("ORD-")
    assert Decimal(body["subtotal"]) == Decimal("24.00")
    assert Decimal(body["tax"]) == Decimal("1.20")
    assert Decimal(body["total"]) == Decimal("25.20")

    patty.refresh_from_db()
    bun.refresh_from_db()
    reservation.refresh_from_db()
    assert patty.quantity_in_stock == Decimal("700.000")
    assert bun.quantity_in_stock == Decimal("18.000")
    assert reservation.status == Reservation.Status.SEATED
    assert StockMovement.objects.filter(order_id=order_id, reason="order").count() == 2

    # Price change on MenuItem later MUST NOT change existing order's snapshot or totals
    manager_client.patch(f"/api/menu/{burger.id}/", {"price": "19.99"}, format="json")
    detail = customer_client.get(f"/api/orders/{order_id}/")
    assert detail.status_code == 200
    assert Decimal(detail.json()["items"][0]["unit_price"]) == Decimal("12.00")
    assert Decimal(detail.json()["total"]) == Decimal("25.20")


@pytest.mark.django_db
def test_insufficient_stock_rolls_back_entire_order(customer_client):
    dough = InventoryItemFactory(
        name="Pizza Dough", unit="pcs", quantity_in_stock=Decimal("10.000")
    )
    truffle = InventoryItemFactory(
        name="Black Truffle", unit="g", quantity_in_stock=Decimal("15.000")
    )

    flatbread = MenuItemFactory(name="Garlic Flatbread", price=Decimal("8.00"))
    RecipeIngredientFactory(
        menu_item=flatbread, inventory_item=dough, quantity_required=Decimal("1.000")
    )

    truffle_pizza = MenuItemFactory(name="Truffle Pizza", price=Decimal("24.00"))
    RecipeIngredientFactory(
        menu_item=truffle_pizza, inventory_item=dough, quantity_required=Decimal("1.000")
    )
    RecipeIngredientFactory(
        menu_item=truffle_pizza, inventory_item=truffle, quantity_required=Decimal("10.000")
    )

    # Request 1 flatbread + 2 truffle pizzas -> needs 20g truffle, only 15g available!
    resp = customer_client.post(
        "/api/orders/",
        {
            "order_type": "takeaway",
            "items": [
                {"menu_item": flatbread.id, "quantity": 1},
                {"menu_item": truffle_pizza.id, "quantity": 2},
            ],
        },
        format="json",
    )
    assert resp.status_code == 409
    err = resp.json()["error"]
    assert err["code"] == "INSUFFICIENT_STOCK"
    assert len(err["details"]["insufficient"]) == 1
    assert err["details"]["insufficient"][0]["item"] == "Black Truffle"

    # Verify atomic rollback: dough untouched, 0 orders, 0 stock movements
    dough.refresh_from_db()
    truffle.refresh_from_db()
    assert dough.quantity_in_stock == Decimal("10.000")
    assert truffle.quantity_in_stock == Decimal("15.000")
    assert Order.objects.count() == 0
    assert StockMovement.objects.count() == 0


@pytest.mark.django_db
def test_order_rejects_inactive_item_and_creates_single_stock_alert(
    customer_client, manager_client
):
    matcha = InventoryItemFactory(
        name="Matcha Powder",
        unit="g",
        quantity_in_stock=Decimal("30.000"),
        reorder_level=Decimal("20.000"),
    )
    latte = MenuItemFactory(name="Matcha Latte", price=Decimal("6.00"), is_active=True)
    RecipeIngredientFactory(
        menu_item=latte, inventory_item=matcha, quantity_required=Decimal("12.000")
    )

    secret_item = MenuItemFactory(name="Archived Dish", price=Decimal("10.00"), is_active=False)
    inactive_resp = customer_client.post(
        "/api/orders/",
        {"order_type": "takeaway", "items": [{"menu_item": secret_item.id, "quantity": 1}]},
        format="json",
    )
    assert inactive_resp.status_code == 400

    # First order drops matcha 30 -> 18 (<= 20 reorder_level) -> creates 1 open StockAlert
    o1 = customer_client.post(
        "/api/orders/",
        {"order_type": "takeaway", "items": [{"menu_item": latte.id, "quantity": 1}]},
        format="json",
    )
    assert o1.status_code == 201
    assert StockAlert.objects.filter(inventory_item=matcha, resolved_at__isnull=True).count() == 1

    # Second order drops matcha 18 -> 6 -> still only 1 open StockAlert (no duplicate)
    o2 = customer_client.post(
        "/api/orders/",
        {"order_type": "takeaway", "items": [{"menu_item": latte.id, "quantity": 1}]},
        format="json",
    )
    assert o2.status_code == 201
    assert StockAlert.objects.filter(inventory_item=matcha, resolved_at__isnull=True).count() == 1

    # Restock resolves open alert
    manager_client.post(
        f"/api/inventory/{matcha.id}/restock/",
        {"quantity": "50.000"},
        format="json",
    )
    assert StockAlert.objects.filter(inventory_item=matcha, resolved_at__isnull=True).count() == 0


@pytest.mark.django_db
def test_order_status_machine_cancel_stock_restoration_and_permissions(
    customer_user, other_customer_user, customer_client, staff_client
):
    salmon = InventoryItemFactory(
        name="Salmon Fillet",
        unit="g",
        quantity_in_stock=Decimal("600.000"),
        reorder_level=Decimal("500.000"),
    )
    bowl = MenuItemFactory(name="Salmon Poke Bowl", price=Decimal("18.00"))
    RecipeIngredientFactory(
        menu_item=bowl, inventory_item=salmon, quantity_required=Decimal("200.000")
    )

    # Order #1: walk full lifecycle pending -> preparing -> ready -> served -> paid
    r1 = customer_client.post(
        "/api/orders/",
        {"order_type": "delivery", "items": [{"menu_item": bowl.id, "quantity": 1}]},
        format="json",
    )
    oid1 = r1.json()["id"]

    # Permissions check
    assert customer_client.get("/api/orders/").status_code == 403
    assert customer_client.get(f"/api/orders/{oid1}/").status_code == 200
    stranger_client = APIClient()
    stranger_client.force_authenticate(user=other_customer_user)
    assert stranger_client.get(f"/api/orders/{oid1}/").status_code in (403, 404)
    assert (
        customer_client.post(
            f"/api/orders/{oid1}/status/", {"status": "preparing"}, format="json"
        ).status_code
        == 403
    )
    assert customer_client.post(f"/api/orders/{oid1}/cancel/").status_code == 403

    # Invalid jump pending -> served -> 409
    bad_jump = staff_client.post(
        f"/api/orders/{oid1}/status/",
        {"status": "served"},
        format="json",
    )
    assert bad_jump.status_code == 409
    assert bad_jump.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"

    for next_status in ("preparing", "ready", "served", "paid"):
        step = staff_client.post(
            f"/api/orders/{oid1}/status/",
            {"status": next_status},
            format="json",
        )
        assert step.status_code == 200
        assert step.json()["status"] == next_status

    # Cannot cancel once paid (or ready/served) -> 409
    assert staff_client.post(f"/api/orders/{oid1}/cancel/").status_code == 409

    # Order #2: drops salmon 400 -> 200, move to preparing, then cancel -> stock restored to 400!
    r2 = customer_client.post(
        "/api/orders/",
        {"order_type": "takeaway", "items": [{"menu_item": bowl.id, "quantity": 1}]},
        format="json",
    )
    oid2 = r2.json()["id"]
    salmon.refresh_from_db()
    assert salmon.quantity_in_stock == Decimal("200.000")

    staff_client.post(f"/api/orders/{oid2}/status/", {"status": "preparing"}, format="json")
    cancelled = staff_client.post(f"/api/orders/{oid2}/cancel/")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == Order.Status.CANCELLED

    salmon.refresh_from_db()
    assert salmon.quantity_in_stock == Decimal("400.000")
    assert StockMovement.objects.filter(
        order_id=oid2,
        reason=StockMovement.Reason.ORDER_CANCEL,
        change=Decimal("200.000"),
    ).exists()

    # Staff list filter check
    filtered = staff_client.get("/api/orders/?status=paid&order_type=delivery")
    assert filtered.status_code == 200
    assert [o["id"] for o in filtered.json()["results"]] == [oid1]
