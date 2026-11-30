from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.accounts.permissions import IsManager, IsOwnerOrStaff, IsStaff, is_staff_or_above

from .filters import ReservationFilter
from .models import Reservation, Table
from .serializers import AvailabilityQuerySerializer, ReservationSerializer, TableSerializer
from .services import create_reservation, get_available_tables, transition_reservation


@extend_schema_view(
    list=extend_schema(tags=["Tables"], summary="List dining tables (staff+)"),
    retrieve=extend_schema(tags=["Tables"], summary="Retrieve dining table details (staff+)"),
    create=extend_schema(tags=["Tables"], summary="Create a dining table (manager+)"),
    update=extend_schema(tags=["Tables"], summary="Replace dining table (manager+)"),
    partial_update=extend_schema(tags=["Tables"], summary="Update dining table (manager+)"),
    destroy=extend_schema(tags=["Tables"], summary="Delete dining table (manager+)"),
)
class TableViewSet(viewsets.ModelViewSet):
    queryset = Table.objects.all()
    serializer_class = TableSerializer
    filterset_fields = ["location", "is_active"]
    ordering_fields = ["number", "capacity"]

    def get_permissions(self):
        if self.action == "availability":
            return [AllowAny()]
        if self.action in {"list", "retrieve"}:
            return [IsStaff()]
        return [IsManager()]

    @extend_schema(
        tags=["Tables"],
        summary="Check available tables for a requested datetime, party size, and duration",
        parameters=[
            OpenApiParameter(
                name="datetime",
                type=str,
                required=True,
                description="ISO-8601 reservation start datetime",
            ),
            OpenApiParameter(
                name="party_size",
                type=int,
                required=True,
                description="Number of guests",
            ),
            OpenApiParameter(
                name="duration",
                type=int,
                required=False,
                description="Duration in minutes (default 90)",
            ),
        ],
        responses={200: TableSerializer(many=True)},
    )
    @action(detail=False, methods=["get"], url_path="availability", authentication_classes=[])
    def availability(self, request):
        query = AvailabilityQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        tables = get_available_tables(
            reserved_for=query.validated_data["datetime"],
            party_size=query.validated_data["party_size"],
            duration_minutes=query.validated_data["duration"],
        )
        return Response(TableSerializer(tables, many=True).data)


@extend_schema_view(
    list=extend_schema(
        tags=["Reservations"],
        summary="List reservations (staff see all; customers see own)",
    ),
    retrieve=extend_schema(
        tags=["Reservations"],
        summary="Retrieve reservation details (owner or staff)",
    ),
    create=extend_schema(
        tags=["Reservations"],
        summary="Book a reservation with row locking and automatic table assignment",
    ),
)
class ReservationViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = ReservationSerializer
    filterset_class = ReservationFilter
    search_fields = ["customer_name", "customer_phone"]
    ordering_fields = ["reserved_for", "created_at", "party_size"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Reservation.objects.none()
        user = self.request.user
        qs = Reservation.objects.select_related("table", "customer")
        if is_staff_or_above(user):
            return qs.all()
        if user and user.is_authenticated:
            return qs.filter(customer=user)
        return qs.none()

    def get_permissions(self):
        if self.action == "create":
            return [AllowAny()]
        if self.action in {"list", "retrieve", "cancel"}:
            return [IsOwnerOrStaff()]
        return [IsStaff()]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vd = serializer.validated_data
        reservation = create_reservation(
            party_size=vd["party_size"],
            reserved_for=vd["reserved_for"],
            duration_minutes=vd.get("duration_minutes", 90),
            customer_name=vd["customer_name"],
            customer_phone=vd.get("customer_phone", ""),
            special_requests=vd.get("special_requests", ""),
            table=vd.get("table"),
            customer=request.user,
        )
        output = ReservationSerializer(reservation, context=self.get_serializer_context())
        return Response(output.data, status=status.HTTP_201_CREATED)

    @extend_schema(
        tags=["Reservations"],
        summary="Cancel a booked reservation (owner or staff)",
        request=None,
        responses={200: ReservationSerializer},
    )
    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        reservation = self.get_object()
        updated = transition_reservation(
            reservation_id=reservation.pk,
            target_status=Reservation.Status.CANCELLED,
        )
        return Response(ReservationSerializer(updated).data)

    @extend_schema(
        tags=["Reservations"],
        summary="Mark a booked reservation as seated (staff+)",
        request=None,
        responses={200: ReservationSerializer},
    )
    @action(detail=True, methods=["post"], url_path="seat")
    def seat(self, request, pk=None):
        reservation = self.get_object()
        updated = transition_reservation(
            reservation_id=reservation.pk,
            target_status=Reservation.Status.SEATED,
        )
        return Response(ReservationSerializer(updated).data)

    @extend_schema(
        tags=["Reservations"],
        summary="Mark a seated reservation as completed (staff+)",
        request=None,
        responses={200: ReservationSerializer},
    )
    @action(detail=True, methods=["post"], url_path="complete")
    def complete(self, request, pk=None):
        reservation = self.get_object()
        updated = transition_reservation(
            reservation_id=reservation.pk,
            target_status=Reservation.Status.COMPLETED,
        )
        return Response(ReservationSerializer(updated).data)

    @extend_schema(
        tags=["Reservations"],
        summary="Mark a booked reservation as no-show (staff+)",
        request=None,
        responses={200: ReservationSerializer},
    )
    @action(detail=True, methods=["post"], url_path="no-show")
    def no_show(self, request, pk=None):
        reservation = self.get_object()
        updated = transition_reservation(
            reservation_id=reservation.pk,
            target_status=Reservation.Status.NO_SHOW,
        )
        return Response(ReservationSerializer(updated).data)
