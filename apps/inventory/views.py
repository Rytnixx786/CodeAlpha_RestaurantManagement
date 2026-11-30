from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IsManager, IsStaff

from .filters import InventoryItemFilter
from .models import InventoryItem
from .serializers import (
    InventoryItemSerializer,
    RestockSerializer,
    StockAdjustSerializer,
    StockMovementSerializer,
)
from .services import adjust_item_stock, restock_item


@extend_schema_view(
    list=extend_schema(tags=["Inventory"], summary="List inventory items (staff+)"),
    retrieve=extend_schema(tags=["Inventory"], summary="Retrieve an inventory item (staff+)"),
    create=extend_schema(tags=["Inventory"], summary="Create an inventory item (manager+)"),
    update=extend_schema(tags=["Inventory"], summary="Replace inventory item metadata (manager+)"),
    partial_update=extend_schema(
        tags=["Inventory"], summary="Update inventory item metadata (manager+)"
    ),
    destroy=extend_schema(tags=["Inventory"], summary="Delete an inventory item (manager+)"),
)
class InventoryItemViewSet(viewsets.ModelViewSet):
    queryset = InventoryItem.objects.all()
    serializer_class = InventoryItemSerializer
    filterset_class = InventoryItemFilter
    search_fields = ["name"]
    ordering_fields = ["name", "quantity_in_stock", "reorder_level", "cost_per_unit"]

    def get_permissions(self):
        if self.action in {"list", "retrieve"}:
            return [IsStaff()]
        return [IsManager()]

    @extend_schema(
        tags=["Inventory"],
        summary="Restock an inventory item and resolve alerts if replenished (manager+)",
        request=RestockSerializer,
        responses={200: InventoryItemSerializer},
    )
    @action(detail=True, methods=["post"], url_path="restock")
    def restock(self, request, pk=None):
        item = self.get_object()
        serializer = RestockSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = restock_item(
            item_id=item.pk,
            quantity=serializer.validated_data["quantity"],
            actor=request.user,
            note=serializer.validated_data["note"],
        )
        return Response(InventoryItemSerializer(updated).data, status=status.HTTP_200_OK)

    @extend_schema(
        tags=["Inventory"],
        summary="Record manual stock adjustment or waste (manager+)",
        request=StockAdjustSerializer,
        responses={200: InventoryItemSerializer},
    )
    @action(detail=True, methods=["post"], url_path="adjust")
    def adjust(self, request, pk=None):
        item = self.get_object()
        serializer = StockAdjustSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = adjust_item_stock(
            item_id=item.pk,
            change=serializer.validated_data["change"],
            reason=serializer.validated_data["reason"],
            actor=request.user,
            note=serializer.validated_data["note"],
        )
        return Response(InventoryItemSerializer(updated).data, status=status.HTTP_200_OK)

    @extend_schema(
        tags=["Inventory"],
        summary="List stock movements audit trail for an inventory item (manager+)",
        responses={200: StockMovementSerializer(many=True)},
    )
    @action(detail=True, methods=["get"], url_path="movements")
    def movements(self, request, pk=None):
        item = self.get_object()
        qs = item.movements.select_related("inventory_item", "created_by", "order").all()
        page = self.paginate_queryset(qs)
        if page is not None:
            serializer = StockMovementSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = StockMovementSerializer(qs, many=True)
        return Response(serializer.data)
