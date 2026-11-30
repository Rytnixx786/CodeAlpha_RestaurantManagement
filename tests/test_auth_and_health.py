from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.inventory.models import InventoryItem
from apps.menu.models import MenuItem, RecipeIngredient
from apps.tables.models import Table

from .factories import CategoryFactory, InventoryItemFactory, MenuItemFactory, ReservationFactory


@pytest.mark.django_db
def test_health_and_openapi_schema(api_client):
    health = api_client.get("/api/health/")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "database": "ok"}

    schema = api_client.get("/api/schema/")
    assert schema.status_code == 200
    assert "openapi" in schema.content.decode("utf-8").lower()


@pytest.mark.django_db
def test_role_groups_created_by_data_migration():
    manager_group = Group.objects.get(name="Manager")
    staff_group = Group.objects.get(name="Staff")
    assert manager_group.permissions.count() > staff_group.permissions.count()
    assert staff_group.permissions.filter(codename="add_order").exists()


@pytest.mark.django_db
def test_auth_register_login_refresh_and_me(api_client):
    reg = api_client.post(
        "/api/auth/register/",
        {
            "email": "  NewGuest@Example.com ",
            "password": "StrongPassword123!",
            "first_name": "Maya",
            "last_name": "Lin",
            "phone": "+15559999",
            "role": "admin",  # must be ignored -> customer
        },
        format="json",
    )
    assert reg.status_code == 201
    data = reg.json()
    assert data["email"] == "newguest@example.com"
    assert data["role"] == User.Role.CUSTOMER

    dup = api_client.post(
        "/api/auth/register/",
        {"email": "newguest@example.com", "password": "StrongPassword123!"},
        format="json",
    )
    assert dup.status_code == 400
    assert dup.json()["error"]["code"] == "VALIDATION_ERROR"

    unauth_me = api_client.get("/api/auth/me/")
    assert unauth_me.status_code == 401
    assert unauth_me.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

    login = api_client.post(
        "/api/auth/login/",
        {"email": "newguest@example.com", "password": "StrongPassword123!"},
        format="json",
    )
    assert login.status_code == 200
    tokens = login.json()
    assert "access" in tokens and "refresh" in tokens

    refreshed = api_client.post(
        "/api/auth/refresh/",
        {"refresh": tokens["refresh"]},
        format="json",
    )
    assert refreshed.status_code == 200
    assert "access" in refreshed.json()

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    me = api_client.patch("/api/auth/me/", {"first_name": "May"}, format="json")
    assert me.status_code == 200
    assert me.json()["first_name"] == "May"


@pytest.mark.django_db
def test_database_check_and_unique_constraints():
    with pytest.raises(IntegrityError), transaction.atomic():
        InventoryItem.objects.create(
            name="Bad Stock",
            unit=InventoryItem.Unit.KILOGRAM,
            quantity_in_stock=Decimal("-1.000"),
            reorder_level=Decimal("1.000"),
            cost_per_unit=Decimal("2.00"),
        )

    cat = CategoryFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        MenuItem.objects.create(
            name="Free Dish",
            category=cat,
            price=Decimal("0.00"),
        )

    with pytest.raises(IntegrityError), transaction.atomic():
        Table.objects.create(number=99, capacity=0, location=Table.Location.INDOOR)

    with pytest.raises(IntegrityError), transaction.atomic():
        ReservationFactory(party_size=0)

    item = MenuItemFactory()
    ing = InventoryItemFactory()
    RecipeIngredient.objects.create(
        menu_item=item,
        inventory_item=ing,
        quantity_required=Decimal("10.000"),
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        RecipeIngredient.objects.create(
            menu_item=item,
            inventory_item=ing,
            quantity_required=Decimal("20.000"),
        )
