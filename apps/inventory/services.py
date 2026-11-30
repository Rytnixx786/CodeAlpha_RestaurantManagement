from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.common.exceptions import DomainError

from .models import InventoryItem, StockAlert, StockMovement


def sync_stock_alerts(item: InventoryItem) -> None:
    if item.quantity_in_stock <= item.reorder_level:
        has_open_alert = StockAlert.objects.filter(
            inventory_item=item,
            resolved_at__isnull=True,
        ).exists()
        if not has_open_alert:
            StockAlert.objects.create(
                inventory_item=item,
                level_at_alert=item.quantity_in_stock,
            )
    else:
        StockAlert.objects.filter(
            inventory_item=item,
            resolved_at__isnull=True,
        ).update(resolved_at=timezone.now())


@transaction.atomic
def restock_item(*, item_id: int, quantity: Decimal, actor, note: str = "") -> InventoryItem:
    item = InventoryItem.objects.select_for_update().get(pk=item_id)
    InventoryItem.objects.filter(pk=item.pk).update(
        quantity_in_stock=F("quantity_in_stock") + quantity,
        updated_at=timezone.now(),
    )
    item.refresh_from_db()
    StockMovement.objects.create(
        inventory_item=item,
        change=quantity,
        reason=StockMovement.Reason.RESTOCK,
        created_by=actor if getattr(actor, "is_authenticated", False) else None,
        note=note,
    )
    sync_stock_alerts(item)
    return item


@transaction.atomic
def adjust_item_stock(
    *,
    item_id: int,
    change: Decimal,
    reason: str,
    actor,
    note: str = "",
) -> InventoryItem:
    item = InventoryItem.objects.select_for_update().get(pk=item_id)
    new_qty = item.quantity_in_stock + change
    if new_qty < Decimal("0.000"):
        raise DomainError(
            409,
            "INSUFFICIENT_STOCK",
            "Stock adjustment cannot reduce quantity below zero.",
            {
                "item": item.name,
                "available": str(item.quantity_in_stock),
                "requested_change": str(change),
            },
        )
    InventoryItem.objects.filter(pk=item.pk).update(
        quantity_in_stock=F("quantity_in_stock") + change,
        updated_at=timezone.now(),
    )
    item.refresh_from_db()
    StockMovement.objects.create(
        inventory_item=item,
        change=change,
        reason=reason,
        created_by=actor if getattr(actor, "is_authenticated", False) else None,
        note=note,
    )
    sync_stock_alerts(item)
    return item
