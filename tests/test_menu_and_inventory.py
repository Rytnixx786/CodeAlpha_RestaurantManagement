from decimal import Decimal

import pytest

from apps.inventory.models import InventoryItem, StockAlert, StockMovement

from .factories import (
    CategoryFactory,
    InventoryItemFactory,
    MenuItemFactory,
    RecipeIngredientFactory,
)


@pytest.mark.django_db
def test_category_crud_and_permissions(api_client, staff_client, manager_client):
    cat = CategoryFactory(name="Starters", display_order=1)

    res = api_client.get("/api/categories/")
    assert res.status_code == 200
    assert res.json()["count"] == 1

    assert (
        staff_client.post("/api/categories/", {"name": "Mains"}, format="json").status_code == 403
    )

    created = manager_client.post(
        "/api/categories/",
        {"name": "Mains", "display_order": 2},
        format="json",
    )
    assert created.status_code == 201
    mains_id = created.json()["id"]

    patched = manager_client.patch(
        f"/api/categories/{mains_id}/",
        {"display_order": 3},
        format="json",
    )
    assert patched.status_code == 200
    assert patched.json()["display_order"] == 3

    deleted = manager_client.delete(f"/api/categories/{cat.id}/")
    assert deleted.status_code == 204


@pytest.mark.django_db
def test_menu_nested_recipe_write_availability_and_filters(
    api_client, staff_client, manager_client
):
    starters = CategoryFactory(name="Starters", display_order=1)
    mains = CategoryFactory(name="Mains", display_order=2)
    flour = InventoryItemFactory(name="Flour", unit="g", quantity_in_stock=Decimal("500.000"))
    cheese = InventoryItemFactory(name="Mozzarella", unit="g", quantity_in_stock=Decimal("100.000"))

    assert (
        staff_client.post(
            "/api/menu/",
            {"name": "Pizza", "category": mains.id, "price": "15.00"},
            format="json",
        ).status_code
        == 403
    )

    # Reject duplicate ingredient in nested recipe payload
    dup_resp = manager_client.post(
        "/api/menu/",
        {
            "name": "Bad Pizza",
            "category": mains.id,
            "price": "15.00",
            "recipe_ingredients": [
                {"inventory_item": flour.id, "quantity_required": "200.000"},
                {"inventory_item": flour.id, "quantity_required": "100.000"},
            ],
        },
        format="json",
    )
    assert dup_resp.status_code == 400

    pizza_resp = manager_client.post(
        "/api/menu/",
        {
            "name": "Margherita Pizza",
            "category": mains.id,
            "description": "Wood-fired classic pizza",
            "price": "16.00",
            "prep_time_minutes": 20,
            "recipe_ingredients": [
                {"inventory_item": flour.id, "quantity_required": "250.000"},
                {"inventory_item": cheese.id, "quantity_required": "120.000"},
            ],
        },
        format="json",
    )
    assert pizza_resp.status_code == 201
    pizza_data = pizza_resp.json()
    pizza_id = pizza_data["id"]
    # Cheese only has 100g < 120g required -> unavailable!
    assert pizza_data["is_available"] is False

    soup = MenuItemFactory(name="Tomato Soup", category=starters, price=Decimal("8.50"))
    RecipeIngredientFactory(
        menu_item=soup, inventory_item=flour, quantity_required=Decimal("50.000")
    )

    # Filter available=true -> only Tomato Soup
    avail = api_client.get("/api/menu/?available=true")
    assert avail.status_code == 200
    names = [item["name"] for item in avail.json()["results"]]
    assert names == ["Tomato Soup"]

    # Filter category, price range, search
    by_cat = api_client.get(f"/api/menu/?category={mains.id}")
    assert [i["name"] for i in by_cat.json()["results"]] == ["Margherita Pizza"]

    by_price = api_client.get("/api/menu/?min_price=10&max_price=20")
    assert [i["name"] for i in by_price.json()["results"]] == ["Margherita Pizza"]

    by_search = api_client.get("/api/menu/?search=wood-fired")
    assert [i["name"] for i in by_search.json()["results"]] == ["Margherita Pizza"]

    # Patch recipe to require 80g cheese -> becomes available immediately
    patched = manager_client.patch(
        f"/api/menu/{pizza_id}/",
        {
            "recipe_ingredients": [
                {"inventory_item": flour.id, "quantity_required": "250.000"},
                {"inventory_item": cheese.id, "quantity_required": "80.000"},
            ]
        },
        format="json",
    )
    assert patched.status_code == 200
    assert patched.json()["is_available"] is True

    # Deactivating menu item makes is_available false even with sufficient stock
    deactivated = manager_client.patch(
        f"/api/menu/{pizza_id}/",
        {"is_active": False},
        format="json",
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_available"] is False


@pytest.mark.django_db
def test_inventory_endpoints_restock_adjust_alerts_and_movements(
    customer_client, staff_client, manager_client
):
    beans = InventoryItemFactory(
        name="Coffee Beans",
        unit=InventoryItem.Unit.GRAM,
        quantity_in_stock=Decimal("150.000"),
        reorder_level=Decimal("200.000"),
    )
    milk = InventoryItemFactory(
        name="Whole Milk",
        unit=InventoryItem.Unit.MILLILITER,
        quantity_in_stock=Decimal("2000.000"),
        reorder_level=Decimal("500.000"),
    )
    alert = StockAlert.objects.create(inventory_item=beans, level_at_alert=Decimal("150.000"))

    # Permissions
    assert customer_client.get("/api/inventory/").status_code == 403
    assert staff_client.get("/api/inventory/").status_code == 200
    assert (
        staff_client.post(
            "/api/inventory/",
            {"name": "Sugar", "unit": "kg", "quantity_in_stock": "5.000"},
            format="json",
        ).status_code
        == 403
    )
    assert (
        staff_client.post(
            f"/api/inventory/{beans.id}/restock/",
            {"quantity": "100.000"},
            format="json",
        ).status_code
        == 403
    )

    # Low stock filter
    low = staff_client.get("/api/inventory/?low_stock=true")
    assert low.status_code == 200
    assert [i["name"] for i in low.json()["results"]] == ["Coffee Beans"]

    # Partial restock keeping stock <= reorder_level keeps alert open
    r1 = manager_client.post(
        f"/api/inventory/{beans.id}/restock/",
        {"quantity": "50.000", "note": "Small bag"},
        format="json",
    )
    assert r1.status_code == 200
    alert.refresh_from_db()
    assert alert.resolved_at is None

    # Restock above reorder_level resolves open alert
    r2 = manager_client.post(
        f"/api/inventory/{beans.id}/restock/",
        {"quantity": "300.000", "note": "Weekly delivery"},
        format="json",
    )
    assert r2.status_code == 200
    assert Decimal(r2.json()["quantity_in_stock"]) == Decimal("500.000")
    alert.refresh_from_db()
    assert alert.resolved_at is not None

    # Adjust cannot drop below zero
    bad_adj = manager_client.post(
        f"/api/inventory/{milk.id}/adjust/",
        {"change": "-2500.000", "reason": "waste", "note": "Spill"},
        format="json",
    )
    assert bad_adj.status_code in (400, 409)
    milk.refresh_from_db()
    assert milk.quantity_in_stock == Decimal("2000.000")

    # Valid negative adjustment crossing reorder_level creates alert
    ok_adj = manager_client.post(
        f"/api/inventory/{milk.id}/adjust/",
        {"change": "-1600.000", "reason": "waste", "note": "Expired cartons"},
        format="json",
    )
    assert ok_adj.status_code == 200
    assert Decimal(ok_adj.json()["quantity_in_stock"]) == Decimal("400.000")
    assert StockAlert.objects.filter(inventory_item=milk, resolved_at__isnull=True).count() == 1

    # Audit trail movements endpoint
    movements = manager_client.get(f"/api/inventory/{beans.id}/movements/")
    assert movements.status_code == 200
    assert movements.json()["count"] == 2
    assert all(m["reason"] == StockMovement.Reason.RESTOCK for m in movements.json()["results"])
