from django.contrib import admin

from .models import Reservation, Table


@admin.register(Table)
class TableAdmin(admin.ModelAdmin):
    list_display = ("number", "capacity", "location", "is_active")
    list_filter = ("location", "is_active")
    search_fields = ("number",)


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "table",
        "customer_name",
        "party_size",
        "reserved_for",
        "reserved_until",
        "status",
    )
    list_filter = ("status", "table__location", "reserved_for")
    search_fields = ("customer_name", "customer_phone", "customer__email")
    readonly_fields = ("reserved_until", "created_at", "updated_at")
