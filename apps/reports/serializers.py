from rest_framework import serializers

from apps.inventory.serializers import InventoryItemSerializer, StockAlertSerializer


class OrderTypeBreakdownSerializer(serializers.Serializer):
    order_type = serializers.CharField()
    order_count = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=12, decimal_places=2)


class TopMenuItemRowSerializer(serializers.Serializer):
    menu_item_id = serializers.IntegerField()
    name = serializers.CharField()
    category = serializers.CharField(required=False)
    quantity_sold = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=12, decimal_places=2)


class HourlyBreakdownSerializer(serializers.Serializer):
    hour = serializers.IntegerField()
    order_count = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=12, decimal_places=2)


class DailySalesReportSerializer(serializers.Serializer):
    date = serializers.DateField()
    order_count = serializers.IntegerField()
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2)
    tax = serializers.DecimalField(max_digits=12, decimal_places=2)
    revenue = serializers.DecimalField(max_digits=12, decimal_places=2)
    avg_order_value = serializers.DecimalField(max_digits=12, decimal_places=2)
    by_order_type = OrderTypeBreakdownSerializer(many=True)
    top_items = TopMenuItemRowSerializer(many=True)
    hourly_breakdown = HourlyBreakdownSerializer(many=True)


class DailySeriesPointSerializer(serializers.Serializer):
    date = serializers.DateField()
    order_count = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=12, decimal_places=2)


class SalesRangeReportSerializer(serializers.Serializer):
    from_date = serializers.DateField(source="from")
    to_date = serializers.DateField(source="to")
    total_orders = serializers.IntegerField()
    total_revenue = serializers.DecimalField(max_digits=12, decimal_places=2)
    days = DailySeriesPointSerializer(many=True)


class LowStockReportSerializer(serializers.Serializer):
    low_stock_count = serializers.IntegerField()
    open_alert_count = serializers.IntegerField()
    low_stock_items = InventoryItemSerializer(many=True)
    open_alerts = StockAlertSerializer(many=True)


class TopItemsReportSerializer(serializers.Serializer):
    days = serializers.IntegerField()
    items = TopMenuItemRowSerializer(many=True)
