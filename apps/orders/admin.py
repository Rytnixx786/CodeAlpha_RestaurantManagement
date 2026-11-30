from django.contrib import admin

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("menu_item", "quantity", "unit_price", "line_total", "notes")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "order_number",
        "order_type",
        "status",
        "table",
        "subtotal",
        "tax",
        "total",
        "created_by",
        "created_at",
    )
    list_filter = ("status", "order_type", "created_at")
    search_fields = ("order_number", "created_by__email")
    readonly_fields = ("order_number", "subtotal", "tax", "total", "created_at", "updated_at")
    inlines = [OrderItemInline]
