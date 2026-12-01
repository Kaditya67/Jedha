import hashlib
from collections.abc import Callable

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

WHITELIST_STATUSES = {200, 201, 204}


class ResponseCacheMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        max_age: int = 300,
        cache_control: str = "private",
        etag_include_body: Callable[[bytes], bool] = lambda b: len(b) > 256,
    ) -> None:
        self.app = app
        self.max_age = max_age
        self.cache_control = cache_control
        self.etag_include_body = etag_include_body

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET")
        if method not in ("GET", "HEAD"):
            await self.app(scope, receive, send)
            return

        body_chunks: list[bytes] = []
        send_lock = False
        response_start: Message | None = None

        async def send_with_cache(message: Message) -> None:
            nonlocal send_lock, response_start
            if message["type"] == "http.response.start":
                status = message.get("status", 200)
                if status not in WHITELIST_STATUSES:
                    send_lock = True
                    await send(message)
                    return
                headers = MutableHeaders(scope=message)
                headers.setdefault(
                    "cache-control",
                    f"{self.cache_control}, max-age={self.max_age}",
                )
                headers.setdefault("vary", "Accept-Encoding")
                response_start = message
                return
            if message["type"] == "http.response.body":
                if send_lock:
                    await send(message)
                    return
                body_chunks.append(message.get("body", b""))
                more_body = message.get("more_body", False)
                if more_body:
                    return
                full_body = b"".join(body_chunks)
                status = response_start["status"] if response_start else 200
                if self.etag_include_body(full_body) and status in WHITELIST_STATUSES:
                    etag = hashlib.sha256(full_body).hexdigest()[:32]
                else:
                    etag = None

                if response_start:
                    if etag:
                        MutableHeaders(scope=response_start).setdefault(
                            "etag", f'"{etag}"'
                        )
                    await send(response_start)
                await send(
                    {
                        "type": "http.response.body",
                        "body": full_body,
                        "more_body": False,
                    }
                )
                return
            await send(message)

        await self.app(scope, receive, send_with_cache)


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault(
                    "strict-transport-security",
                    "max-age=31536000; includeSubDomains",
                )
                headers.setdefault("x-content-type-options", "nosniff")
                headers.setdefault("x-frame-options", "DENY")
                headers.setdefault("referrer-policy", "same-origin")
                headers.setdefault(
                    "permissions-policy",
                    "camera=(), microphone=(), geolocation=()",
                )
            await send(message)

        await self.app(scope, receive, send_with_headers)
