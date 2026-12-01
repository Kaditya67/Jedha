from unittest.mock import AsyncMock, MagicMock, patch

import jwt
import pytest

from app.users.authentication import (
    authenticate_request,
    get_user_from_token,
    is_valid_api_credentials,
    quick_jwt_check,
    validate_token_with_server,
)
from app.users.models import TokenUser


def _patch_client():
    return patch(
        "app.users.authentication.get_httpx_client",
        return_value=MagicMock(post=AsyncMock()),
    )


@pytest.fixture(autouse=True)
def clear_cache():
    from app.core.cache import cache

    cache.clear()


class TestQuickJwtCheck:
    def test_valid_jwt_structure(self):
        token = jwt.encode(
            {"sub": "123", "exp": 9999999999}, "secret", algorithm="HS256"
        )
        payload = quick_jwt_check(token)
        assert payload["sub"] == "123"

    def test_expired_token(self):
        token = jwt.encode({"sub": "123", "exp": 1}, "secret", algorithm="HS256")
        with pytest.raises(PermissionError, match="expired"):
            quick_jwt_check(token)

    def test_invalid_token_string(self):
        with pytest.raises(PermissionError, match="Invalid"):
            quick_jwt_check("not-a-token")


class TestValidateTokenWithServer:
    async def test_dantooine_validation_success(self):
        with _patch_client() as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_post.return_value.post.return_value = mock_response
            result = await validate_token_with_server(
                "test-token", "dantooine", {"user_id": "42"}
            )
            assert result == {"user_id": "42"}

    async def test_dantooine_validation_rejected(self):
        with _patch_client() as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 401
            mock_post.return_value.post.return_value = mock_response
            with pytest.raises(PermissionError, match="Invalid token"):
                await validate_token_with_server("test-token", "dantooine", {})

    async def test_unknown_issuer(self):
        with pytest.raises(PermissionError, match="Unknown issuer"):
            await validate_token_with_server("tok", "unknown", {})

    async def test_cached_valid_result(self):
        from app.core.cache import cache
        from app.users.authentication import _get_token_cache_key

        cache_key = _get_token_cache_key("cached-token")
        cache.set(cache_key, {"user_id": "99"}, ttl=300)

        result = await validate_token_with_server(
            "cached-token", "dantooine", {"user_id": "99"}
        )
        assert result == {"user_id": "99"}


class TestIsValidApiCredentials:
    async def test_valid_credentials(self):
        with _patch_client() as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json = MagicMock(return_value={"coruscant_id": "c1"})
            mock_post.return_value.post.return_value = mock_response
            valid, cid = await is_valid_api_credentials("key", "secret")
            assert valid is True
            assert cid == "c1"

    async def test_invalid_credentials(self):
        with _patch_client() as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 403
            mock_post.return_value.post.return_value = mock_response
            valid, _ = await is_valid_api_credentials("bad-key", "bad-secret")
            assert valid is False

    async def test_cached_result(self):
        from app.core.cache import cache
        from app.users.authentication import _get_api_cache_key

        cache_key = _get_api_cache_key("cached-key", "cached-secret")
        cache.set(cache_key, (True, "c1"), ttl=300)

        valid, cid = await is_valid_api_credentials("cached-key", "cached-secret")
        assert valid is True
        assert cid == "c1"


class TestGetUserFromToken:
    def test_valid_payload(self):
        user = get_user_from_token("token", {"user_id": "42"})
        assert isinstance(user, TokenUser)
        assert user.user_id == "42"
        assert user.role == "user"
        assert user.is_employee is False

    def test_no_user_id_in_payload(self):
        user = get_user_from_token("token", {"role": "admin"})
        assert user is None

    def test_decodes_token_without_payload(self):
        import time

        token = jwt.encode(
            {"user_id": "99", "exp": int(time.time()) + 3600},
            "a" * 32,
            algorithm="HS256",
        )
        user = get_user_from_token(token)
        assert user.user_id == "99"

    def test_invalid_token(self):
        user = get_user_from_token("not-a-token")
        assert user is None


class TestAuthenticateRequest:
    async def test_no_auth_headers(self):
        request = MagicMock(spec=["headers", "url", "method", "client"])
        request.headers = {}
        request.url.path = "/api/some-path"
        request.method = "GET"
        with pytest.raises(PermissionError, match="Authentication credentials"):
            await authenticate_request(request)

    async def test_open_path_returns_anonymous(self):
        for path in ["/docs", "/openapi.json", "/redoc", "/api/health/"]:
            request = MagicMock(spec=["headers", "url", "method", "client"])
            request.headers = {}
            request.url.path = path
            request.method = "GET"
            user = await authenticate_request(request)
            assert isinstance(user, TokenUser)
            assert user.is_authenticated is False

    async def test_open_path_post_still_requires_auth(self):
        request = MagicMock(spec=["headers", "url", "method", "client"])
        request.headers = {}
        request.url.path = "/docs"
        request.method = "POST"
        with pytest.raises(PermissionError, match="Authentication credentials"):
            await authenticate_request(request)
