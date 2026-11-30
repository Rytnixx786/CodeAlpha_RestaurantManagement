import django_filters

from .models import MenuItem


class MenuItemFilter(django_filters.FilterSet):
    category = django_filters.CharFilter(method="filter_category")
    available = django_filters.BooleanFilter(method="filter_available")
    min_price = django_filters.NumberFilter(field_name="price", lookup_expr="gte")
    max_price = django_filters.NumberFilter(field_name="price", lookup_expr="lte")

    class Meta:
        model = MenuItem
        fields = ("category", "available", "is_active", "min_price", "max_price")

    def filter_category(self, queryset, name, value):
        if value.isdigit():
            return queryset.filter(category_id=int(value))
        return queryset.filter(category__name__iexact=value)

    def filter_available(self, queryset, name, value: bool):
        return queryset.filter(_is_available=value)
