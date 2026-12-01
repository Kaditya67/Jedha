from typing import Any

from app.users.models import TokenUser


class BasePermission:
    @classmethod
    def has_permission(cls, user: TokenUser) -> bool:
        return False

    @classmethod
    def has_object_permission(cls, user: TokenUser, obj: Any) -> bool:
        return cls.has_permission(user)


class AllowAny(BasePermission):
    @classmethod
    def has_permission(cls, user: TokenUser) -> bool:
        return True


class AllowAuthenticated(BasePermission):
    @classmethod
    def has_permission(cls, user: TokenUser) -> bool:
        return user.is_authenticated


class AllowStaff(BasePermission):
    @classmethod
    def has_permission(cls, user: TokenUser) -> bool:
        return user.is_authenticated and user.is_staff


class AllowSuperuser(BasePermission):
    @classmethod
    def has_permission(cls, user: TokenUser) -> bool:
        return user.is_authenticated and user.is_superuser


class AllowRole:
    def __init__(self, *roles: str):
        self._roles = roles

    def has_permission(self, user: TokenUser) -> bool:
        return user.is_authenticated and user.role in self._roles
