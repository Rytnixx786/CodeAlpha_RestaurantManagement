from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Count, F, Sum
from django.db.models.functions import Coalesce, ExtractHour, TruncDate
from django.utils import timezone
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsManager
from apps.inventory.models import InventoryItem, StockAlert
from apps.inventory.serializers import InventoryItemSerializer, StockAlertSerializer
from apps.orders.models import Order, OrderItem

from .serializers import (
    DailySalesReportSerializer,
    LowStockReportSerializer,
    SalesRangeReportSerializer,
    TopItemsReportSerializer,
)


def _fmt_money(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


class DailySalesReportView(APIView):
    permission_classes = [IsManager]

    @extend_schema(
        tags=["Reports"],
        summary="Daily sales summary with order-type, top-item, and hourly breakdowns (manager+)",
        parameters=[
            OpenApiParameter(
                name="date",
                type=str,
                required=False,
                description="Target date YYYY-MM-DD (defaults to today)",
            ),
        ],
        responses={200: DailySalesReportSerializer},
    )
    def get(self, request):
        raw_date = request.query_params.get("date")
        if raw_date:
            target_date = parse_date(raw_date)
            if target_date is None:
                raise ValidationError({"date": "Invalid date format. Expected YYYY-MM-DD."})
        else:
            target_date = timezone.localdate()

        orders_qs = Order.objects.filter(created_at__date=target_date).exclude(
            status=Order.Status.CANCELLED
        )
        agg = orders_qs.aggregate(
            order_count=Count("id"),
            subtotal=Coalesce(Sum("subtotal"), Decimal("0.00")),
            tax=Coalesce(Sum("tax"), Decimal("0.00")),
            revenue=Coalesce(Sum("total"), Decimal("0.00")),
        )
        order_count = agg["order_count"]
        revenue = agg["revenue"]
        avg_val = (
            (revenue / Decimal(order_count)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if order_count > 0
            else Decimal("0.00")
        )

        by_type = [
            {
                "order_type": row["order_type"],
                "order_count": row["order_count"],
                "revenue": _fmt_money(row["revenue"]),
            }
            for row in orders_qs.values("order_type")
            .annotate(
                order_count=Count("id"),
                revenue=Coalesce(Sum("total"), Decimal("0.00")),
            )
            .order_by("order_type")
        ]

        top_items = [
            {
                "menu_item_id": row["menu_item_id"],
                "name": row["menu_item__name"],
                "quantity_sold": row["quantity_sold"],
                "revenue": _fmt_money(row["revenue"]),
            }
            for row in OrderItem.objects.filter(order__in=orders_qs)
            .values("menu_item_id", "menu_item__name")
            .annotate(
                quantity_sold=Coalesce(Sum("quantity"), 0),
                revenue=Coalesce(Sum("line_total"), Decimal("0.00")),
            )
            .order_by("-quantity_sold", "-revenue")[:5]
        ]

        hourly = [
            {
                "hour": row["hour"],
                "order_count": row["order_count"],
                "revenue": _fmt_money(row["revenue"]),
            }
            for row in orders_qs.annotate(hour=ExtractHour("created_at"))
            .values("hour")
            .annotate(
                order_count=Count("id"),
                revenue=Coalesce(Sum("total"), Decimal("0.00")),
            )
            .order_by("hour")
        ]

        return Response(
            {
                "date": target_date.isoformat(),
                "order_count": order_count,
                "subtotal": _fmt_money(agg["subtotal"]),
                "tax": _fmt_money(agg["tax"]),
                "revenue": _fmt_money(revenue),
                "avg_order_value": _fmt_money(avg_val),
                "by_order_type": by_type,
                "top_items": top_items,
                "hourly_breakdown": hourly,
            }
        )


class SalesRangeReportView(APIView):
    permission_classes = [IsManager]

    @extend_schema(
        tags=["Reports"],
        summary="Per-day revenue and order count series across a date range (manager+)",
        parameters=[
            OpenApiParameter(name="from", type=str, required=False, description="YYYY-MM-DD"),
            OpenApiParameter(name="to", type=str, required=False, description="YYYY-MM-DD"),
        ],
        responses={200: SalesRangeReportSerializer},
    )
    def get(self, request):
        today = timezone.localdate()
        raw_from = request.query_params.get("from")
        raw_to = request.query_params.get("to")

        date_to = parse_date(raw_to) if raw_to else today
        date_from = (
            parse_date(raw_from) if raw_from else (date_to - timedelta(days=6) if date_to else None)
        )

        if date_from is None or date_to is None:
            raise ValidationError("Invalid date format for 'from' or 'to'. Expected YYYY-MM-DD.")
        if date_from > date_to:
            raise ValidationError({"from": "'from' date cannot be after 'to' date."})
        if (date_to - date_from).days > 366:
            raise ValidationError("Date range cannot exceed 366 days.")

        qs = Order.objects.filter(
            created_at__date__gte=date_from,
            created_at__date__lte=date_to,
        ).exclude(status=Order.Status.CANCELLED)

        grouped = {
            row["day"]: row
            for row in qs.annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(
                order_count=Count("id"),
                revenue=Coalesce(Sum("total"), Decimal("0.00")),
            )
        }

        days_series = []
        total_orders = 0
        total_revenue = Decimal("0.00")
        cursor = date_from
        while cursor <= date_to:
            entry = grouped.get(cursor)
            cnt = entry["order_count"] if entry else 0
            rev = entry["revenue"] if entry else Decimal("0.00")
            total_orders += cnt
            total_revenue += rev
            days_series.append(
                {
                    "date": cursor.isoformat(),
                    "order_count": cnt,
                    "revenue": _fmt_money(rev),
                }
            )
            cursor += timedelta(days=1)

        return Response(
            {
                "from": date_from.isoformat(),
                "to": date_to.isoformat(),
                "total_orders": total_orders,
                "total_revenue": _fmt_money(total_revenue),
                "days": days_series,
            }
        )


class LowStockReportView(APIView):
    permission_classes = [IsManager]

    @extend_schema(
        tags=["Reports"],
        summary="List low-stock inventory items and unresolved stock alerts (manager+)",
        responses={200: LowStockReportSerializer},
    )
    def get(self, request):
        low_items = list(
            InventoryItem.objects.filter(quantity_in_stock__lte=F("reorder_level")).order_by("name")
        )
        open_alerts = list(
            StockAlert.objects.filter(resolved_at__isnull=True)
            .select_related("inventory_item")
            .order_by("-created_at")
        )
        return Response(
            {
                "low_stock_count": len(low_items),
                "open_alert_count": len(open_alerts),
                "low_stock_items": InventoryItemSerializer(low_items, many=True).data,
                "open_alerts": StockAlertSerializer(open_alerts, many=True).data,
            }
        )


class TopItemsReportView(APIView):
    permission_classes = [IsManager]

    @extend_schema(
        tags=["Reports"],
        summary="Top-selling menu items over the last N days (manager+)",
        parameters=[
            OpenApiParameter(
                name="days",
                type=int,
                required=False,
                description="Lookback window in days (default 7)",
            ),
        ],
        responses={200: TopItemsReportSerializer},
    )
    def get(self, request):
        raw_days = request.query_params.get("days", "7")
        try:
            days = int(raw_days)
        except ValueError as err:
            raise ValidationError({"days": "Days must be a positive integer."}) from err
        if days < 1 or days > 365:
            raise ValidationError({"days": "Days must be between 1 and 365."})

        since = timezone.now() - timedelta(days=days)
        rows = (
            OrderItem.objects.filter(order__created_at__gte=since)
            .exclude(order__status=Order.Status.CANCELLED)
            .values("menu_item_id", "menu_item__name", "menu_item__category__name")
            .annotate(
                quantity_sold=Coalesce(Sum("quantity"), 0),
                revenue=Coalesce(Sum("line_total"), Decimal("0.00")),
            )
            .order_by("-quantity_sold", "-revenue")[:10]
        )
        items = [
            {
                "menu_item_id": r["menu_item_id"],
                "name": r["menu_item__name"],
                "category": r["menu_item__category__name"],
                "quantity_sold": r["quantity_sold"],
                "revenue": _fmt_money(r["revenue"]),
            }
            for r in rows
        ]
        return Response({"days": days, "items": items})
