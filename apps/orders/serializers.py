from rest_framework import serializers

from apps.menu.models import MenuItem
from apps.tables.models import Reservation, Table

from .models import Order, OrderItem


class OrderItemWriteSerializer(serializers.Serializer):
    menu_item = serializers.PrimaryKeyRelatedField(queryset=MenuItem.objects.all())
    quantity = serializers.IntegerField(min_value=1)
    notes = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class OrderItemReadSerializer(serializers.ModelSerializer):
    menu_item_name = serializers.CharField(source="menu_item.name", read_only=True)

    class Meta:
        model = OrderItem
        fields = (
            "id",
            "menu_item",
            "menu_item_name",
            "quantity",
            "unit_price",
            "line_total",
            "notes",
        )
        read_only_fields = fields


class OrderCreateSerializer(serializers.Serializer):
    order_type = serializers.ChoiceField(
        choices=Order.OrderType.choices,
        default=Order.OrderType.DINE_IN,
    )
    table = serializers.PrimaryKeyRelatedField(
        queryset=Table.objects.all(),
        required=False,
        allow_null=True,
        default=None,
    )
    reservation = serializers.PrimaryKeyRelatedField(
        queryset=Reservation.objects.all(),
        required=False,
        allow_null=True,
        default=None,
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    items = OrderItemWriteSerializer(many=True, allow_empty=False)


class OrderReadSerializer(serializers.ModelSerializer):
    table_number = serializers.IntegerField(
        source="table.number",
        read_only=True,
        allow_null=True,
    )
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True)
    items = OrderItemReadSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = (
            "id",
            "order_number",
            "order_type",
            "status",
            "table",
            "table_number",
            "reservation",
            "subtotal",
            "tax",
            "total",
            "notes",
            "created_by",
            "created_by_email",
            "items",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class OrderStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Order.Status.choices)
