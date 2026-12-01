import hashlib
import logging

import httpx
import jwt
from fastapi import Request

from app.core.cache import cache
from app.core.config import get_app_settings
from app.core.rate_limit import rate_limit_check
from app.users.models import AnonymousUser, TokenUser

logger = logging.getLogger(__name__)

_httpx_client: httpx.AsyncClient | None = None


def get_httpx_client() -> httpx.AsyncClient:
    global _httpx_client
    if _httpx_client is None:
        _httpx_client = httpx.AsyncClient(http2=True, timeout=10)
    return _httpx_client


async def close_httpx_client() -> None:
    global _httpx_client
    if _httpx_client is not None:
        await _httpx_client.aclose()
        _httpx_client = None


OPEN_PREFIXES = {
    "/docs",
    "/openapi.json",
    "/redoc",
    "/api/health",
}


def _is_open_path(path: str) -> bool:
    for prefix in OPEN_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return True
    return False


def _get_token_cache_key(token: str) -> str:
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return f"token_valid:{token_hash}"


def _get_api_cache_key(api_key: str, api_secret: str) -> str:
    key_hash = hashlib.sha256(f"{api_key}:{api_secret}".encode()).hexdigest()
    return f"api_credentials_valid:{key_hash}"


def _get_employee_cache_key(token: str) -> str:
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return f"employee_token:{token_hash}"


def _normalize_token(token: str) -> str:
    if token.lower().startswith(("jwt ", "bearer ")):
        return token.split(" ", 1)[1]
    return token


def quick_jwt_check(token: str) -> dict:
    try:
        payload = jwt.decode(
            _normalize_token(token),
            algorithms=["HS256"],
            options={"verify_signature": False, "verify_exp": True},
        )
        return payload
    except jwt.ExpiredSignatureError:
        raise PermissionError("Token expired.")
    except jwt.DecodeError:
        raise PermissionError("Invalid JWT structure.")
    except Exception:
        raise PermissionError("Invalid token.")


async def validate_token_with_server(token: str, issuer: str, payload: dict) -> dict:
    settings = get_app_settings()
    normalized_token = _normalize_token(token)

    cache_key = _get_token_cache_key(normalized_token)
    cached = cache.get(cache_key)
    if cached is not None:
        if isinstance(cached, dict):
            return cached
        raise PermissionError("Token rejected by auth server.")

    if issuer == "dantooine":
        url = f"{settings.dantooine_url}/v2/auth/token/verify/"
    elif issuer == "coruscant":
        url = f"{settings.coruscant_url}/v1/user/token/verify/"
    else:
        raise PermissionError("Unknown issuer in token.")

    try:
        response = await get_httpx_client().post(url, json={"token": normalized_token})
    except Exception as e:
        logger.error("Token validation request failed: %s", e)
        raise PermissionError("Failed to validate token with auth server.")

    if response.status_code == 200:
        cache.set(cache_key, payload, ttl=300)
        return payload
    else:
        cache.set(cache_key, False, ttl=120)
        raise PermissionError("Invalid token according to auth server.")


async def is_valid_api_credentials(
    api_key: str, api_secret: str
) -> tuple[bool, str | None]:
    settings = get_app_settings()
    cache_key = _get_api_cache_key(api_key, api_secret)

    cached_result = cache.get(cache_key)
    if cached_result is not None:
        return cached_result

    try:
        response = await get_httpx_client().post(
            f"{settings.coruscant_url}/v2/application/validate/pair/",
            json={"api_key": api_key, "api_secret": api_secret},
        )
    except Exception as e:
        logger.error("API credential validation request failed: %s", e)
        return False, None

    if response.status_code != 200:
        cache.set(cache_key, (False, None), ttl=300)
        return False, None

    coruscant_id = response.json().get("coruscant_id")
    result = (True, coruscant_id)
    cache.set(cache_key, result, ttl=300)
    return result


def get_user_from_token(token: str, payload: dict | None = None) -> TokenUser | None:
    try:
        if payload is None:
            token_data = jwt.decode(
                _normalize_token(token),
                algorithms=["HS256"],
                options={"verify_signature": False},
            )
        else:
            token_data = payload
        user_id = token_data.get("user_id")
        if user_id:
            return TokenUser(
                token=token, user_id=str(user_id), role="user", is_employee=False
            )
        return None
    except Exception as error:
        logger.error(error)
        return None


async def get_employee_from_token(token: str) -> TokenUser | None:
    settings = get_app_settings()
    cache_key = _get_employee_cache_key(token)

    cached_employee = cache.get(cache_key)
    if cached_employee is not None:
        return cached_employee

    employee_query = "query { me {id role {identifier title} company {id} store {id}} }"

    try:
        response = await get_httpx_client().post(
            f"{settings.coruscant_url}/graph/",
            json={"query": employee_query},
            headers={"Authorization": str(token)},
        )
    except Exception as e:
        logger.error("Employee token validation request failed: %s", e)
        return None

    if response.status_code != 200:
        logger.error("Employee validation failed: %s", await response.json())
        return None

    employee_data = response.json().get("data", {}).get("me")
    if employee_data:
        employee = TokenUser(token=token)
        employee.user_id = employee_data.get("id")
        employee.role = employee_data.get("role", {}).get("identifier")
        employee.company_id = employee_data.get("company", {}).get("id")
        employee.is_employee = True

        cache.set(cache_key, employee, ttl=300)
        return employee

    return None


async def authenticate_request(request: Request) -> TokenUser:
    path = request.url.path

    if _is_open_path(path) and request.method == "GET":
        return AnonymousUser

    api_key = request.headers.get("api-key") or request.headers.get("API-KEY")
    api_secret = request.headers.get("api-secret") or request.headers.get("API-SECRET")
    authorization = request.headers.get("authorization") or request.headers.get(
        "Authorization"
    )

    if not authorization and not (api_key and api_secret):
        raise PermissionError(
            "Authentication credentials were not provided. "
            "Include a valid JWT token or API key/secret pair in your headers."
        )

    if authorization:
        try:
            decoded = quick_jwt_check(authorization)
        except PermissionError:
            client_host = request.client.host if request.client else "unknown"
            rate_limit_check(f"auth_fail:{client_host}", max_attempts=10, window=60)
            raise

        issuer = decoded.get("iss")
        validated_payload = await validate_token_with_server(
            authorization, issuer, decoded
        )

        if issuer == "dantooine":
            if not (api_key and api_secret):
                raise PermissionError("API key and secret required for authentication.")
            status, company_id = await is_valid_api_credentials(api_key, api_secret)
            if not status:
                raise PermissionError("Invalid API key or secret.")

            user = get_user_from_token(authorization, payload=validated_payload)
            if user:
                user.company_id = company_id
            return user or AnonymousUser

        elif issuer == "coruscant":
            employee = await get_employee_from_token(authorization)
            if not employee:
                raise PermissionError("Invalid employee token.")
            return employee

        else:
            raise PermissionError("Unknown issuer in token.")

    if api_key and api_secret:
        status, company_id = await is_valid_api_credentials(api_key, api_secret)
        if not status:
            raise PermissionError("Invalid API key or secret.")
        return TokenUser(  # nosec: B106
            token="",
            user_id="api_user",
            role="api",
            company_id=company_id,
            is_employee=False,
        )

    raise PermissionError("Authentication credentials were not provided.")
