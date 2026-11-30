from datetime import timedelta
from decimal import Decimal

import factory
from django.utils import timezone

from apps.accounts.models import User
from apps.inventory.models import InventoryItem
from apps.menu.models import Category, MenuItem, RecipeIngredient
from apps.orders.models import Order, OrderItem
from apps.tables.models import Reservation, Table


def future_dining_slot(days_ahead: int = 1, hour: int = 18, minute: int = 0):
    base = timezone.localtime(timezone.now()) + timedelta(days=days_ahead)
    return base.replace(hour=hour, minute=minute, second=0, microsecond=0)


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f"user{n}@example.com")
    first_name = factory.Faker("first_name")
    last_name = factory.Faker("last_name")
    phone = "+15550100"
    role = User.Role.CUSTOMER

    @factory.post_generation
    def password(self, create, extracted, **kwargs):
        raw = extracted or "TestPass123!"
        self.set_password(raw)
        if create:
            self.save(update_fields=["password"])


class AdminFactory(UserFactory):
    email = factory.Sequence(lambda n: f"admin{n}@example.com")
    role = User.Role.ADMIN
    is_staff = True
    is_superuser = True


class ManagerFactory(UserFactory):
    email = factory.Sequence(lambda n: f"manager{n}@example.com")
    role = User.Role.MANAGER
    is_staff = True


class StaffFactory(UserFactory):
    email = factory.Sequence(lambda n: f"staff{n}@example.com")
    role = User.Role.STAFF
    is_staff = True


class CustomerFactory(UserFactory):
    email = factory.Sequence(lambda n: f"customer{n}@example.com")
    role = User.Role.CUSTOMER


class CategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Category

    name = factory.Sequence(lambda n: f"Category {n}")
    display_order = factory.Sequence(lambda n: n)


class InventoryItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = InventoryItem

    name = factory.Sequence(lambda n: f"Ingredient {n}")
    unit = InventoryItem.Unit.GRAM
    quantity_in_stock = Decimal("1000.000")
    reorder_level = Decimal("200.000")
    cost_per_unit = Decimal("0.05")


class MenuItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MenuItem

    name = factory.Sequence(lambda n: f"Dish {n}")
    category = factory.SubFactory(CategoryFactory)
    description = "Freshly prepared house specialty."
    price = Decimal("14.50")
    is_active = True
    prep_time_minutes = 15


class RecipeIngredientFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = RecipeIngredient

    menu_item = factory.SubFactory(MenuItemFactory)
    inventory_item = factory.SubFactory(InventoryItemFactory)
    quantity_required = Decimal("100.000")


class TableFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Table

    number = factory.Sequence(lambda n: n + 1)
    capacity = 4
    location = Table.Location.INDOOR
    is_active = True


class ReservationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Reservation

    table = factory.SubFactory(TableFactory)
    customer = factory.SubFactory(CustomerFactory)
    customer_name = "Alex Rivera"
    customer_phone = "+15550199"
    party_size = 2
    reserved_for = factory.LazyFunction(lambda: future_dining_slot(days_ahead=2, hour=19))
    duration_minutes = 90
    status = Reservation.Status.BOOKED


class OrderFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Order

    order_number = factory.Sequence(lambda n: f"ORD-TEST-{n + 1:04d}")
    order_type = Order.OrderType.TAKEAWAY
    status = Order.Status.PENDING
    subtotal = Decimal("14.50")
    tax = Decimal("0.73")
    total = Decimal("15.23")
    created_by = factory.SubFactory(CustomerFactory)


class OrderItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = OrderItem

    order = factory.SubFactory(OrderFactory)
    menu_item = factory.SubFactory(MenuItemFactory)
    quantity = 1
    unit_price = Decimal("14.50")
    line_total = Decimal("14.50")
