from decimal import Decimal

from rest_framework import serializers

from .models import InventoryItem, StockAlert, StockMovement


class InventoryItemSerializer(serializers.ModelSerializer):
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model = InventoryItem
        fields = (
            "id",
            "name",
            "unit",
            "quantity_in_stock",
            "reorder_level",
            "cost_per_unit",
            "is_low_stock",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "is_low_stock", "created_at", "updated_at")

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None:
            fields["quantity_in_stock"].read_only = True
        return fields

    def validate_quantity_in_stock(self, value: Decimal) -> Decimal:
        if value < 0:
            raise serializers.ValidationError("Quantity in stock cannot be negative.")
        return value

    def validate_reorder_level(self, value: Decimal) -> Decimal:
        if value < 0:
            raise serializers.ValidationError("Reorder level cannot be negative.")
        return value

    def validate_cost_per_unit(self, value: Decimal) -> Decimal:
        if value < 0:
            raise serializers.ValidationError("Cost per unit cannot be negative.")
        return value


class RestockSerializer(serializers.Serializer):
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")

    def validate_quantity(self, value: Decimal) -> Decimal:
        if value <= 0:
            raise serializers.ValidationError("Restock quantity must be greater than zero.")
        return value


class StockAdjustSerializer(serializers.Serializer):
    change = serializers.DecimalField(max_digits=12, decimal_places=3)
    reason = serializers.ChoiceField(
        choices=[
            (StockMovement.Reason.ADJUSTMENT, "Manual Adjustment"),
            (StockMovement.Reason.WASTE, "Waste / Spoilage"),
        ],
        default=StockMovement.Reason.ADJUSTMENT,
    )
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")

    def validate_change(self, value: Decimal) -> Decimal:
        if value == 0:
            raise serializers.ValidationError("Stock change must be non-zero.")
        return value


class StockMovementSerializer(serializers.ModelSerializer):
    inventory_item_name = serializers.CharField(source="inventory_item.name", read_only=True)
    created_by_email = serializers.EmailField(
        source="created_by.email",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = StockMovement
        fields = (
            "id",
            "inventory_item",
            "inventory_item_name",
            "change",
            "reason",
            "order",
            "created_by",
            "created_by_email",
            "note",
            "created_at",
        )
        read_only_fields = fields


class StockAlertSerializer(serializers.ModelSerializer):
    inventory_item_name = serializers.CharField(source="inventory_item.name", read_only=True)
    unit = serializers.CharField(source="inventory_item.unit", read_only=True)
    current_stock = serializers.DecimalField(
        source="inventory_item.quantity_in_stock",
        max_digits=12,
        decimal_places=3,
        read_only=True,
    )
    reorder_level = serializers.DecimalField(
        source="inventory_item.reorder_level",
        max_digits=12,
        decimal_places=3,
        read_only=True,
    )

    class Meta:
        model = StockAlert
        fields = (
            "id",
            "inventory_item",
            "inventory_item_name",
            "unit",
            "level_at_alert",
            "current_stock",
            "reorder_level",
            "created_at",
            "resolved_at",
        )
        read_only_fields = fields
