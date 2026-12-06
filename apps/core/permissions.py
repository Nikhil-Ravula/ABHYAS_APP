"""Shared DRF permission classes."""
from rest_framework.permissions import BasePermission


class IsSuperuser(BasePermission):
    """Allow access only to Django superusers."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_superuser)


class IsStaffOrSuperuser(BasePermission):
    """Allow access to staff or superuser accounts."""

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_staff or request.user.is_superuser)
        )

