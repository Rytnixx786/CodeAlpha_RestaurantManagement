from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.inventory.models import InventoryItem, StockMovement
from apps.inventory.services import sync_stock_alerts
from apps.menu.models import MenuItem, RecipeIngredient
from apps.tables.models import Reservation, Table

from .models import Order, OrderItem

FORWARD_ORDER_TRANSITIONS: dict[str, set[str]] = {
    Order.Status.PENDING: {Order.Status.PREPARING},
    Order.Status.PREPARING: {Order.Status.READY},
    Order.Status.READY: {Order.Status.SERVED},
    Order.Status.SERVED: {Order.Status.PAID},
    Order.Status.PAID: set(),
    Order.Status.CANCELLED: set(),
}

CANCELLABLE_ORDER_STATUSES = {
    Order.Status.PENDING,
    Order.Status.PREPARING,
}


@transaction.atomic
def place_order(
    *,
    user,
    order_type: str,
    items_data: list[dict],
    table: Table | None = None,
    reservation: Reservation | None = None,
    notes: str = "",
) -> Order:
    if not items_data:
        raise DomainError(400, "EMPTY_ORDER", "An order must contain at least one item.")

    if reservation is not None:
        if table is None:
            table = reservation.table
        elif reservation.table_id != table.id:
            raise DomainError(
                400,
                "RESERVATION_TABLE_MISMATCH",
                "Reservation does not belong to the specified table.",
            )

    if table is not None and not table.is_active:
        raise DomainError(409, "TABLE_INACTIVE", "Selected table is inactive.")

    menu_item_ids = {entry["menu_item"].id for entry in items_data}
    menu_items_by_id = {mi.id: mi for mi in MenuItem.objects.filter(id__in=menu_item_ids)}

    for entry in items_data:
        qty = entry["quantity"]
        if qty <= 0:
            raise DomainError(400, "INVALID_QUANTITY", "Item quantity must be greater than zero.")
        mi = menu_items_by_id[entry["menu_item"].id]
        if not mi.is_active:
            raise DomainError(
                400,
                "INACTIVE_MENU_ITEM",
                f"Menu item '{mi.name}' is currently inactive.",
            )

    recipes = list(
        RecipeIngredient.objects.filter(menu_item_id__in=menu_item_ids).select_related(
            "inventory_item"
        )
    )
    recipes_by_menu_id: dict[int, list[RecipeIngredient]] = defaultdict(list)
    for ri in recipes:
        recipes_by_menu_id[ri.menu_item_id].append(ri)

    required_by_inv_id: dict[int, Decimal] = defaultdict(lambda: Decimal("0.000"))
    for entry in items_data:
        qty_dec = Decimal(entry["quantity"])
        for ri in recipes_by_menu_id.get(entry["menu_item"].id, []):
            required_by_inv_id[ri.inventory_item_id] += ri.quantity_required * qty_dec

    sorted_inv_ids = sorted(required_by_inv_id.keys())
    locked_inventory = {
        inv.id: inv
        for inv in InventoryItem.objects.select_for_update()
        .filter(id__in=sorted_inv_ids)
        .order_by("id")
    }

    insufficient = []
    for inv_id in sorted_inv_ids:
        inv = locked_inventory[inv_id]
        req_qty = required_by_inv_id[inv_id]
        if inv.quantity_in_stock < req_qty:
            insufficient.append(
                {
                    "item_id": inv.id,
                    "item": inv.name,
                    "unit": inv.unit,
                    "required": str(req_qty),
                    "available": str(inv.quantity_in_stock),
                }
            )

    if insufficient:
        raise DomainError(
            409,
            "INSUFFICIENT_STOCK",
            "Insufficient stock for one or more ingredients.",
            {"insufficient": insufficient},
        )

    line_payloads = []
    subtotal = Decimal("0.00")
    for entry in items_data:
        mi = menu_items_by_id[entry["menu_item"].id]
        qty = entry["quantity"]
        unit_price = mi.price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        line_total = (unit_price * Decimal(qty)).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        subtotal += line_total
        line_payloads.append(
            {
                "menu_item": mi,
                "quantity": qty,
                "unit_price": unit_price,
                "line_total": line_total,
                "notes": entry.get("notes", ""),
            }
        )

    tax = (subtotal * settings.TAX_RATE).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total = subtotal + tax

    order = Order.objects.create(
        order_number=f"TMP-{uuid4().hex[:20]}",
        table=table,
        reservation=reservation,
        order_type=order_type,
        status=Order.Status.PENDING,
        subtotal=subtotal,
        tax=tax,
        total=total,
        created_by=user,
        notes=notes,
    )
    today_code = timezone.localdate().strftime("%Y%m%d")
    order.order_number = f"ORD-{today_code}-{order.pk:04d}"
    order.save(update_fields=["order_number"])

    OrderItem.objects.bulk_create(
        [
            OrderItem(
                order=order,
                menu_item=lp["menu_item"],
                quantity=lp["quantity"],
                unit_price=lp["unit_price"],
                line_total=lp["line_total"],
                notes=lp["notes"],
            )
            for lp in line_payloads
        ]
    )

    now = timezone.now()
    for inv_id in sorted_inv_ids:
        req_qty = required_by_inv_id[inv_id]
        InventoryItem.objects.filter(pk=inv_id).update(
            quantity_in_stock=F("quantity_in_stock") - req_qty,
            updated_at=now,
        )
        inv = InventoryItem.objects.get(pk=inv_id)
        StockMovement.objects.create(
            inventory_item=inv,
            change=-req_qty,
            reason=StockMovement.Reason.ORDER,
            order=order,
            created_by=user,
            note=f"Order {order.order_number}",
        )
        if inv.quantity_in_stock <= inv.reorder_level:
            sync_stock_alerts(inv)

    if reservation is not None and order_type == Order.OrderType.DINE_IN:
        locked_res = Reservation.objects.select_for_update().get(pk=reservation.pk)
        if locked_res.status == Reservation.Status.BOOKED:
            locked_res.status = Reservation.Status.SEATED
            locked_res.save(update_fields=["status", "updated_at"])

    return (
        Order.objects.select_related("table", "reservation", "created_by")
        .prefetch_related("items__menu_item")
        .get(pk=order.pk)
    )


@transaction.atomic
def cancel_order(*, order_id: int, actor) -> Order:
    order = Order.objects.select_for_update().prefetch_related("items__menu_item").get(pk=order_id)
    if order.status not in CANCELLABLE_ORDER_STATUSES:
        raise DomainError(
            409,
            "INVALID_STATUS_TRANSITION",
            f"Cannot cancel order in '{order.status}' status.",
        )

    restore_by_inv_id: dict[int, Decimal] = defaultdict(lambda: Decimal("0.000"))
    prior_movements = list(
        StockMovement.objects.filter(order=order, reason=StockMovement.Reason.ORDER)
    )
    if prior_movements:
        for mv in prior_movements:
            restore_by_inv_id[mv.inventory_item_id] += -mv.change
    else:
        for oi in order.items.all():
            for ri in RecipeIngredient.objects.filter(menu_item_id=oi.menu_item_id):
                restore_by_inv_id[ri.inventory_item_id] += ri.quantity_required * Decimal(
                    oi.quantity
                )

    sorted_inv_ids = sorted(restore_by_inv_id.keys())
    if sorted_inv_ids:
        list(InventoryItem.objects.select_for_update().filter(id__in=sorted_inv_ids).order_by("id"))
        now = timezone.now()
        for inv_id in sorted_inv_ids:
            restore_qty = restore_by_inv_id[inv_id]
            if restore_qty <= 0:
                continue
            InventoryItem.objects.filter(pk=inv_id).update(
                quantity_in_stock=F("quantity_in_stock") + restore_qty,
                updated_at=now,
            )
            inv = InventoryItem.objects.get(pk=inv_id)
            StockMovement.objects.create(
                inventory_item=inv,
                change=restore_qty,
                reason=StockMovement.Reason.ORDER_CANCEL,
                order=order,
                created_by=actor if getattr(actor, "is_authenticated", False) else None,
                note=f"Cancelled {order.order_number}",
            )
            sync_stock_alerts(inv)

    order.status = Order.Status.CANCELLED
    order.save(update_fields=["status", "updated_at"])
    return (
        Order.objects.select_related("table", "reservation", "created_by")
        .prefetch_related("items__menu_item")
        .get(pk=order.pk)
    )


@transaction.atomic
def transition_order_status(*, order_id: int, new_status: str, actor) -> Order:
    if new_status == Order.Status.CANCELLED:
        return cancel_order(order_id=order_id, actor=actor)

    order = Order.objects.select_for_update().get(pk=order_id)
    allowed = FORWARD_ORDER_TRANSITIONS.get(order.status, set())
    if new_status not in allowed:
        raise DomainError(
            409,
            "INVALID_STATUS_TRANSITION",
            f"Cannot transition order from '{order.status}' to '{new_status}'.",
        )
    order.status = new_status
    order.save(update_fields=["status", "updated_at"])
    return (
        Order.objects.select_related("table", "reservation", "created_by")
        .prefetch_related("items__menu_item")
        .get(pk=order.pk)
    )
