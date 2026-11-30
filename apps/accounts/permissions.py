from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import User


def is_manager_or_admin(user) -> bool:
    if not user or not user.is_authenticated:
        return False
    return user.role in {User.Role.MANAGER, User.Role.ADMIN} or user.is_superuser


def is_staff_or_above(user) -> bool:
    if not user or not user.is_authenticated:
        return False
    return user.role in {User.Role.STAFF, User.Role.MANAGER, User.Role.ADMIN} or user.is_superuser


class IsManager(BasePermission):
    def has_permission(self, request, view) -> bool:
        return is_manager_or_admin(request.user)


class IsStaff(BasePermission):
    def has_permission(self, request, view) -> bool:
        return is_staff_or_above(request.user)


class IsManagerOrReadOnly(BasePermission):
    def has_permission(self, request, view) -> bool:
        if request.method in SAFE_METHODS:
            return True
        return is_manager_or_admin(request.user)


class IsOwnerOrStaff(BasePermission):
    def has_permission(self, request, view) -> bool:
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj) -> bool:
        user = request.user
        if is_staff_or_above(user):
            return True
        owner_id = (
            getattr(obj, "created_by_id", None)
            or getattr(obj, "customer_id", None)
            or getattr(obj, "user_id", None)
        )
        return owner_id is not None and owner_id == user.id
