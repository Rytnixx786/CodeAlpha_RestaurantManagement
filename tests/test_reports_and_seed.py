from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.accounts.models import User
from apps.inventory.models import InventoryItem, StockAlert
from apps.menu.models import Category, MenuItem
from apps.orders.models import Order
from apps.tables.models import Table

from .factories import InventoryItemFactory, MenuItemFactory, RecipeIngredientFactory


@pytest.mark.django_db
def test_reports_permissions_and_cancelled_order_exclusion(
    customer_client, staff_client, manager_client
):
    pasta_stock = InventoryItemFactory(
        name="Dry Pasta",
        unit="g",
        quantity_in_stock=Decimal("5000.000"),
        reorder_level=Decimal("500.000"),
    )
    low_herb = InventoryItemFactory(
        name="Fresh Basil",
        unit="g",
        quantity_in_stock=Decimal("40.000"),
        reorder_level=Decimal("100.000"),
    )
    StockAlert.objects.create(inventory_item=low_herb, level_at_alert=Decimal("40.000"))

    pasta = MenuItemFactory(name="Pesto Pasta", price=Decimal("20.00"))
    RecipeIngredientFactory(
        menu_item=pasta,
        inventory_item=pasta_stock,
        quantity_required=Decimal("100.000"),
    )

    # Place 2 valid orders and 1 order that gets cancelled
    o1 = customer_client.post(
        "/api/orders/",
        {"order_type": "dine_in", "items": [{"menu_item": pasta.id, "quantity": 2}]},
        format="json",
    ).json()
    o2 = customer_client.post(
        "/api/orders/",
        {"order_type": "takeaway", "items": [{"menu_item": pasta.id, "quantity": 1}]},
        format="json",
    ).json()
    o3 = customer_client.post(
        "/api/orders/",
        {"order_type": "delivery", "items": [{"menu_item": pasta.id, "quantity": 5}]},
        format="json",
    ).json()
    staff_client.post(f"/api/orders/{o3['id']}/cancel/")

    # Permissions: customer & staff blocked, manager allowed
    for url in (
        "/api/reports/daily-sales/",
        "/api/reports/sales-range/",
        "/api/reports/low-stock/",
        "/api/reports/top-items/",
    ):
        assert customer_client.get(url).status_code == 403
        assert staff_client.get(url).status_code == 403

    today_str = timezone.localdate().isoformat()
    daily = manager_client.get(f"/api/reports/daily-sales/?date={today_str}")
    assert daily.status_code == 200
    d = daily.json()
    # o1 total = 42.00 (40 + 5% tax), o2 total = 21.00 (20 + 5% tax) => 63.00 total, 2 orders!
    assert d["order_count"] == 2
    assert Decimal(d["revenue"]) == Decimal(o1["total"]) + Decimal(o2["total"])
    assert Decimal(d["avg_order_value"]) == Decimal("31.50")
    assert len(d["top_items"]) == 1
    assert d["top_items"][0]["quantity_sold"] == 3  # excludes cancelled 5x!

    # Sales range
    start_str = (timezone.localdate() - timedelta(days=3)).isoformat()
    sr = manager_client.get(f"/api/reports/sales-range/?from={start_str}&to={today_str}")
    assert sr.status_code == 200
    sr_data = sr.json()
    assert sr_data["total_orders"] == 2
    assert Decimal(sr_data["total_revenue"]) == Decimal("63.00")
    assert len(sr_data["days"]) == 4

    # Invalid range from > to -> 400
    assert (
        manager_client.get(f"/api/reports/sales-range/?from={today_str}&to={start_str}").status_code
        == 400
    )

    # Low stock report
    ls = manager_client.get("/api/reports/low-stock/")
    assert ls.status_code == 200
    assert ls.json()["low_stock_count"] == 1
    assert ls.json()["open_alert_count"] == 1

    # Top items report
    top = manager_client.get("/api/reports/top-items/?days=7")
    assert top.status_code == 200
    assert top.json()["items"][0]["quantity_sold"] == 3


@pytest.mark.django_db
def test_seed_demo_command_is_comprehensive_and_idempotent():
    call_command("seed_demo")

    cat_count = Category.objects.count()
    menu_count = MenuItem.objects.count()
    inv_count = InventoryItem.objects.count()
    table_count = Table.objects.count()
    order_count = Order.objects.count()
    user_count = User.objects.count()

    assert cat_count >= 4
    assert menu_count >= 15
    assert inv_count >= 20
    assert table_count >= 10
    assert order_count >= 40
    assert User.objects.filter(role=User.Role.ADMIN).exists()
    assert User.objects.filter(role=User.Role.MANAGER).exists()
    assert User.objects.filter(role=User.Role.STAFF).exists()
    assert User.objects.filter(role=User.Role.CUSTOMER).exists()

    # Running a second time must be idempotent
    call_command("seed_demo")
    assert Category.objects.count() == cat_count
    assert MenuItem.objects.count() == menu_count
    assert InventoryItem.objects.count() == inv_count
    assert Table.objects.count() == table_count
    assert Order.objects.count() == order_count
    assert User.objects.count() == user_count
