from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import IsOwnerOrStaff, IsStaff

from .filters import OrderFilter
from .models import Order
from .serializers import (
    OrderCreateSerializer,
    OrderReadSerializer,
    OrderStatusUpdateSerializer,
)
from .services import cancel_order, place_order, transition_order_status


@extend_schema_view(
    list=extend_schema(tags=["Orders"], summary="List orders with filters (staff+)"),
    retrieve=extend_schema(tags=["Orders"], summary="Retrieve order details (owner or staff)"),
    create=extend_schema(
        tags=["Orders"],
        summary="Place an order with atomic ingredient stock deduction",
        request=OrderCreateSerializer,
        responses={201: OrderReadSerializer},
    ),
)
class OrderViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = OrderReadSerializer
    filterset_class = OrderFilter
    search_fields = ["order_number", "created_by__email"]
    ordering_fields = ["created_at", "total", "status"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Order.objects.none()
        return Order.objects.select_related("table", "reservation", "created_by").prefetch_related(
            "items__menu_item"
        )

    def get_permissions(self):
        if self.action == "create":
            return [IsAuthenticated()]
        if self.action == "retrieve":
            return [IsOwnerOrStaff()]
        return [IsStaff()]

    def create(self, request, *args, **kwargs):
        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vd = serializer.validated_data
        order = place_order(
            user=request.user,
            order_type=vd["order_type"],
            items_data=vd["items"],
            table=vd.get("table"),
            reservation=vd.get("reservation"),
            notes=vd.get("notes", ""),
        )
        return Response(OrderReadSerializer(order).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        tags=["Orders"],
        summary="Transition order status along the kitchen/service state machine (staff+)",
        request=OrderStatusUpdateSerializer,
        responses={200: OrderReadSerializer},
    )
    @action(detail=True, methods=["post"], url_path="status")
    def update_status(self, request, pk=None):
        order = self.get_object()
        serializer = OrderStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = transition_order_status(
            order_id=order.pk,
            new_status=serializer.validated_data["status"],
            actor=request.user,
        )
        return Response(OrderReadSerializer(updated).data)

    @extend_schema(
        tags=["Orders"],
        summary="Cancel a pending or preparing order and restore ingredient stock (staff+)",
        request=None,
        responses={200: OrderReadSerializer},
    )
    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        order = self.get_object()
        updated = cancel_order(order_id=order.pk, actor=request.user)
        return Response(OrderReadSerializer(updated).data)
