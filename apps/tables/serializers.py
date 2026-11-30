from django.utils import timezone
from rest_framework import serializers

from .models import Reservation, Table


class TableSerializer(serializers.ModelSerializer):
    class Meta:
        model = Table
        fields = ("id", "number", "capacity", "location", "is_active", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_number(self, value: int) -> int:
        if value <= 0:
            raise serializers.ValidationError("Table number must be greater than zero.")
        return value

    def validate_capacity(self, value: int) -> int:
        if value <= 0:
            raise serializers.ValidationError("Capacity must be greater than zero.")
        return value


class AvailabilityQuerySerializer(serializers.Serializer):
    datetime = serializers.DateTimeField()
    party_size = serializers.IntegerField(min_value=1)
    duration = serializers.IntegerField(min_value=15, max_value=480, default=90, required=False)

    def validate_datetime(self, value):
        if timezone.is_naive(value):
            return timezone.make_aware(value, timezone.get_current_timezone())
        return value


class ReservationSerializer(serializers.ModelSerializer):
    table = serializers.PrimaryKeyRelatedField(
        queryset=Table.objects.all(),
        required=False,
        allow_null=True,
    )
    table_number = serializers.IntegerField(source="table.number", read_only=True)
    customer_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    customer_phone = serializers.CharField(
        max_length=30,
        required=False,
        allow_blank=True,
        default="",
    )

    class Meta:
        model = Reservation
        fields = (
            "id",
            "table",
            "table_number",
            "customer",
            "customer_name",
            "customer_phone",
            "party_size",
            "reserved_for",
            "duration_minutes",
            "reserved_until",
            "status",
            "special_requests",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "table_number",
            "customer",
            "reserved_until",
            "status",
            "created_at",
            "updated_at",
        )

    def validate_party_size(self, value: int) -> int:
        if value <= 0:
            raise serializers.ValidationError("Party size must be greater than zero.")
        return value

    def validate_reserved_for(self, value):
        if timezone.is_naive(value):
            return timezone.make_aware(value, timezone.get_current_timezone())
        return value

    def validate(self, attrs):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        customer_name = (attrs.get("customer_name") or "").strip()
        if not customer_name:
            if user and user.is_authenticated:
                full_name = f"{user.first_name} {user.last_name}".strip()
                customer_name = full_name or user.email
            else:
                raise serializers.ValidationError(
                    {"customer_name": "Customer name is required for guest reservations."}
                )
        attrs["customer_name"] = customer_name
        if not attrs.get("customer_phone") and user and user.is_authenticated:
            attrs["customer_phone"] = user.phone or ""
        return attrs
