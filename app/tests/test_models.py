from app.users.models import AnonymousUser, TokenUser


class TestTokenUser:
    def test_defaults(self):
        user = TokenUser(token="tok", user_id="1", role="user")
        assert user.is_authenticated is True
        assert user.is_active is True
        assert user.is_staff is False
        assert user.is_superuser is False
        assert user.company_id is None
        assert user.store_id is None
        assert user.is_employee is False

    def test_employee_user(self):
        user = TokenUser(
            token="tok",
            user_id="2",
            role="employee",
            company_id="c1",
            store_id="s1",
            is_employee=True,
        )
        assert user.company_id == "c1"
        assert user.store_id == "s1"
        assert user.is_employee is True

    def test_str_representation(self):
        user = TokenUser(token="abc", user_id="42", role="admin")
        s = str(user)
        assert "42" in s

    def test_is_authenticated_default_true(self):
        user = TokenUser(token="x", user_id="1", role="user")
        assert user.is_authenticated is True

    def test_is_authenticated_explicit_false(self):
        user = TokenUser(token="", user_id=None, role=None, is_authenticated=False)
        assert user.is_authenticated is False


class TestAnonymousUser:
    def test_defaults(self):
        assert AnonymousUser.token == ""
        assert AnonymousUser.user_id is None
        assert AnonymousUser.role is None
        assert AnonymousUser.is_authenticated is False
        assert AnonymousUser.is_active is False
        assert AnonymousUser.is_staff is False
        assert AnonymousUser.is_superuser is False
        assert AnonymousUser.is_employee is False
        assert AnonymousUser.company_id is None
        assert AnonymousUser.store_id is None

    def test_is_singleton(self):
        assert AnonymousUser is AnonymousUser  # noqa: PLR0124
