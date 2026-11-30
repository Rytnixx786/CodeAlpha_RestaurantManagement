from django.db import models
from django.db.models import BooleanField, Case, Exists, F, OuterRef, Q, Value, When

from apps.common.models import TimeStampedModel


class Category(TimeStampedModel):
    name = models.CharField(max_length=100, unique=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "name"]
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class MenuItemQuerySet(models.QuerySet):
    def with_availability(self):
        shortage = RecipeIngredient.objects.filter(
            menu_item=OuterRef("pk"),
            inventory_item__quantity_in_stock__lt=F("quantity_required"),
        )
        return self.annotate(
            _is_available=Case(
                When(Q(is_active=True) & ~Exists(shortage), then=Value(True)),
                default=Value(False),
                output_field=BooleanField(),
            )
        )


class MenuItem(TimeStampedModel):
    name = models.CharField(max_length=150)
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="items",
    )
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True, db_index=True)
    prep_time_minutes = models.PositiveIntegerField(default=15)
    image_url = models.URLField(max_length=500, blank=True)

    objects = MenuItemQuerySet.as_manager()

    class Meta:
        ordering = ["category__display_order", "name"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gt=0),
                name="menu_item_price_gt_0",
            ),
            models.CheckConstraint(
                condition=models.Q(prep_time_minutes__gt=0),
                name="menu_item_prep_time_gt_0",
            ),
        ]

    @property
    def is_available(self) -> bool:
        if hasattr(self, "_is_available"):
            return bool(self._is_available)
        if not self.is_active:
            return False
        if "recipe_ingredients" in getattr(self, "_prefetched_objects_cache", {}):
            return all(
                ri.inventory_item.quantity_in_stock >= ri.quantity_required
                for ri in self.recipe_ingredients.all()
            )
        return not self.recipe_ingredients.filter(
            inventory_item__quantity_in_stock__lt=F("quantity_required")
        ).exists()

    def __str__(self) -> str:
        return f"{self.name} (${self.price})"


class RecipeIngredient(models.Model):
    menu_item = models.ForeignKey(
        MenuItem,
        on_delete=models.CASCADE,
        related_name="recipe_ingredients",
    )
    inventory_item = models.ForeignKey(
        "inventory.InventoryItem",
        on_delete=models.PROTECT,
        related_name="recipe_usages",
    )
    quantity_required = models.DecimalField(max_digits=12, decimal_places=3)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity_required__gt=0),
                name="recipe_qty_required_gt_0",
            ),
            models.UniqueConstraint(
                fields=["menu_item", "inventory_item"],
                name="unique_menu_item_ingredient",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"{self.menu_item.name} -> {self.quantity_required} "
            f"{self.inventory_item.unit} {self.inventory_item.name}"
        )
