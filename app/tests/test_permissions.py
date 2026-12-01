import pytest

from app.users.models import TokenUser
from app.users.permissions import (
    AllowAny,
    AllowAuthenticated,
    AllowRole,
    AllowStaff,
    AllowSuperuser,
    BasePermission,
)


@pytest.fixture
def authenticated_user():
    return TokenUser(
        token="test-token",
        user_id="123",
        role="user",
        is_authenticated=True,
    )


@pytest.fixture
def staff_user():
    return TokenUser(
        token="staff-token",
        user_id="456",
        role="admin",
        is_authenticated=True,
        is_staff=True,
        is_superuser=False,
    )


@pytest.fixture
def superuser():
    return TokenUser(
        token="super-token",
        user_id="789",
        role="superadmin",
        is_authenticated=True,
        is_staff=True,
        is_superuser=True,
    )


@pytest.fixture
def anonymous_user():
    from app.users.models import AnonymousUser

    return AnonymousUser


class TestBasePermission:
    def test_has_permission_returns_false(self):
        assert BasePermission.has_permission(None) is False

    def test_has_object_permission_returns_false(self):
        assert BasePermission.has_object_permission(None, None) is False


class TestAllowAny:
    def test_any_user(self, authenticated_user, anonymous_user):
        assert AllowAny.has_permission(authenticated_user) is True
        assert AllowAny.has_permission(anonymous_user) is True
        assert AllowAny.has_permission(None) is True


class TestAllowAuthenticated:
    def test_authenticated_user(self, authenticated_user):
        assert AllowAuthenticated.has_permission(authenticated_user) is True

    def test_anonymous_user(self, anonymous_user):
        assert AllowAuthenticated.has_permission(anonymous_user) is False

    def test_none_user_raises(self):
        with pytest.raises(AttributeError):
            AllowAuthenticated.has_permission(None)


class TestAllowStaff:
    def test_staff_user(self, staff_user):
        assert AllowStaff.has_permission(staff_user) is True

    def test_superuser(self, superuser):
        assert AllowStaff.has_permission(superuser) is True

    def test_authenticated_user(self, authenticated_user):
        assert AllowStaff.has_permission(authenticated_user) is False

    def test_anonymous_user(self, anonymous_user):
        assert AllowStaff.has_permission(anonymous_user) is False


class TestAllowSuperuser:
    def test_superuser(self, superuser):
        assert AllowSuperuser.has_permission(superuser) is True

    def test_staff_user(self, staff_user):
        assert AllowSuperuser.has_permission(staff_user) is False

    def test_authenticated_user(self, authenticated_user):
        assert AllowSuperuser.has_permission(authenticated_user) is False

    def test_anonymous_user(self, anonymous_user):
        assert AllowSuperuser.has_permission(anonymous_user) is False


class TestAllowRole:
    def test_matching_role(self, authenticated_user):
        perm = AllowRole("user")
        assert perm.has_permission(authenticated_user) is True

    def test_non_matching_role(self, authenticated_user):
        perm = AllowRole("admin")
        assert perm.has_permission(authenticated_user) is False

    def test_multiple_roles(self, staff_user):
        perm = AllowRole("user", "admin")
        assert perm.has_permission(staff_user) is True

    def test_anonymous_user(self, anonymous_user):
        perm = AllowRole("user")
        assert perm.has_permission(anonymous_user) is False
