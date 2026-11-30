from django.contrib import admin

from .models import InventoryItem, StockAlert, StockMovement


@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "unit",
        "quantity_in_stock",
        "reorder_level",
        "cost_per_unit",
        "low_stock_flag",
    )
    list_filter = ("unit",)
    search_fields = ("name",)

    @admin.display(boolean=True, description="Low stock")
    def low_stock_flag(self, obj: InventoryItem) -> bool:
        return obj.is_low_stock


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("inventory_item", "change", "reason", "order", "created_by", "created_at")
    list_filter = ("reason", "created_at")
    search_fields = ("inventory_item__name", "note", "order__order_number")
    readonly_fields = ("created_at",)


@admin.register(StockAlert)
class StockAlertAdmin(admin.ModelAdmin):
    list_display = ("inventory_item", "level_at_alert", "created_at", "resolved_at")
    list_filter = ("resolved_at", "created_at")
    search_fields = ("inventory_item__name",)
    readonly_fields = ("created_at",)
