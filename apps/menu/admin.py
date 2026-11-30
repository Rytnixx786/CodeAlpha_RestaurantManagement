from django.contrib import admin

from .models import Category, MenuItem, RecipeIngredient


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "display_order", "created_at")
    search_fields = ("name",)
    ordering = ("display_order", "name")


class RecipeIngredientInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 1
    autocomplete_fields = ("inventory_item",)


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "price",
        "is_active",
        "available_flag",
        "prep_time_minutes",
    )
    list_filter = ("category", "is_active")
    search_fields = ("name", "description")
    inlines = [RecipeIngredientInline]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("category").with_availability()

    @admin.display(boolean=True, description="Available")
    def available_flag(self, obj: MenuItem) -> bool:
        return obj.is_available
