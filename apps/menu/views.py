from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import viewsets

from apps.accounts.permissions import IsManagerOrReadOnly

from .filters import MenuItemFilter
from .models import Category, MenuItem
from .serializers import CategorySerializer, MenuItemSerializer


@extend_schema_view(
    list=extend_schema(tags=["Menu"], summary="List menu categories"),
    retrieve=extend_schema(tags=["Menu"], summary="Retrieve a menu category"),
    create=extend_schema(tags=["Menu"], summary="Create a menu category (manager+)"),
    update=extend_schema(tags=["Menu"], summary="Replace a menu category (manager+)"),
    partial_update=extend_schema(tags=["Menu"], summary="Update a menu category (manager+)"),
    destroy=extend_schema(tags=["Menu"], summary="Delete a menu category (manager+)"),
)
class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [IsManagerOrReadOnly]
    search_fields = ["name"]
    ordering_fields = ["display_order", "name"]


@extend_schema_view(
    list=extend_schema(tags=["Menu"], summary="Browse menu items with live stock availability"),
    retrieve=extend_schema(tags=["Menu"], summary="Retrieve menu item details and recipe"),
    create=extend_schema(tags=["Menu"], summary="Create menu item with nested recipe (manager+)"),
    update=extend_schema(tags=["Menu"], summary="Replace menu item and recipe (manager+)"),
    partial_update=extend_schema(tags=["Menu"], summary="Update menu item or recipe (manager+)"),
    destroy=extend_schema(tags=["Menu"], summary="Delete menu item (manager+)"),
)
class MenuItemViewSet(viewsets.ModelViewSet):
    serializer_class = MenuItemSerializer
    permission_classes = [IsManagerOrReadOnly]
    filterset_class = MenuItemFilter
    search_fields = ["name", "description", "category__name"]
    ordering_fields = ["price", "name", "prep_time_minutes", "created_at"]

    def get_queryset(self):
        return (
            MenuItem.objects.select_related("category")
            .prefetch_related("recipe_ingredients__inventory_item")
            .with_availability()
        )
