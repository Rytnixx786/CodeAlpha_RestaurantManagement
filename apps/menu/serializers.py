from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from .models import Category, MenuItem, RecipeIngredient


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "display_order", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")


class RecipeIngredientSerializer(serializers.ModelSerializer):
    inventory_item_name = serializers.CharField(source="inventory_item.name", read_only=True)
    unit = serializers.CharField(source="inventory_item.unit", read_only=True)

    class Meta:
        model = RecipeIngredient
        fields = ("id", "inventory_item", "inventory_item_name", "unit", "quantity_required")
        read_only_fields = ("id", "inventory_item_name", "unit")

    def validate_quantity_required(self, value: Decimal) -> Decimal:
        if value <= 0:
            raise serializers.ValidationError("Quantity required must be greater than zero.")
        return value


class MenuItemSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    is_available = serializers.BooleanField(read_only=True)
    recipe_ingredients = RecipeIngredientSerializer(many=True, required=False)

    class Meta:
        model = MenuItem
        fields = (
            "id",
            "name",
            "category",
            "category_name",
            "description",
            "price",
            "is_active",
            "is_available",
            "prep_time_minutes",
            "image_url",
            "recipe_ingredients",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "category_name", "is_available", "created_at", "updated_at")

    def validate_price(self, value: Decimal) -> Decimal:
        if value <= 0:
            raise serializers.ValidationError("Price must be greater than zero.")
        return value

    def validate_prep_time_minutes(self, value: int) -> int:
        if value <= 0:
            raise serializers.ValidationError("Prep time must be greater than zero.")
        return value

    def validate_recipe_ingredients(self, value: list[dict]) -> list[dict]:
        seen_ids: set[int] = set()
        for entry in value:
            inv_id = entry["inventory_item"].id
            if inv_id in seen_ids:
                raise serializers.ValidationError("Duplicate inventory item in recipe_ingredients.")
            seen_ids.add(inv_id)
        return value

    @transaction.atomic
    def create(self, validated_data):
        ingredients_data = validated_data.pop("recipe_ingredients", [])
        menu_item = MenuItem.objects.create(**validated_data)
        if ingredients_data:
            RecipeIngredient.objects.bulk_create(
                [
                    RecipeIngredient(
                        menu_item=menu_item,
                        inventory_item=entry["inventory_item"],
                        quantity_required=entry["quantity_required"],
                    )
                    for entry in ingredients_data
                ]
            )
        return (
            MenuItem.objects.select_related("category")
            .prefetch_related("recipe_ingredients__inventory_item")
            .with_availability()
            .get(pk=menu_item.pk)
        )

    @transaction.atomic
    def update(self, instance: MenuItem, validated_data):
        ingredients_data = validated_data.pop("recipe_ingredients", None)
        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        instance.save()

        if ingredients_data is not None:
            instance.recipe_ingredients.all().delete()
            if ingredients_data:
                RecipeIngredient.objects.bulk_create(
                    [
                        RecipeIngredient(
                            menu_item=instance,
                            inventory_item=entry["inventory_item"],
                            quantity_required=entry["quantity_required"],
                        )
                        for entry in ingredients_data
                    ]
                )

        return (
            MenuItem.objects.select_related("category")
            .prefetch_related("recipe_ingredients__inventory_item")
            .with_availability()
            .get(pk=instance.pk)
        )
