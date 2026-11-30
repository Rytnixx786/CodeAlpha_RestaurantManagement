import pytest
from rest_framework.test import APIClient

from .factories import AdminFactory, CustomerFactory, ManagerFactory, StaffFactory


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def admin_user(db):
    return AdminFactory()


@pytest.fixture
def manager_user(db):
    return ManagerFactory()


@pytest.fixture
def staff_user(db):
    return StaffFactory()


@pytest.fixture
def customer_user(db):
    return CustomerFactory()


@pytest.fixture
def other_customer_user(db):
    return CustomerFactory()


@pytest.fixture
def manager_client(manager_user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=manager_user)
    return client


@pytest.fixture
def staff_client(staff_user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=staff_user)
    return client


@pytest.fixture
def customer_client(customer_user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=customer_user)
    return client
