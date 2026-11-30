import django_filters
from django.db.models import F

from .models import InventoryItem


class InventoryItemFilter(django_filters.FilterSet):
    low_stock = django_filters.BooleanFilter(method="filter_low_stock")

    class Meta:
        model = InventoryItem
        fields = ("unit", "low_stock")

    def filter_low_stock(self, queryset, name, value: bool):
        if value:
            return queryset.filter(quantity_in_stock__lte=F("reorder_level"))
        return queryset.filter(quantity_in_stock__gt=F("reorder_level"))
