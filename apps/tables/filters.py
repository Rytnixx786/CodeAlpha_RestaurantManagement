import django_filters

from .models import Reservation


class ReservationFilter(django_filters.FilterSet):
    date = django_filters.DateFilter(field_name="reserved_for", lookup_expr="date")

    class Meta:
        model = Reservation
        fields = ("status", "table", "date")
