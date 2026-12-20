"""
Cross-cutting request handling, written as plain ASGI middleware:

- RequestContext: request id, access log line, security headers.
- BodySizeLimit: rejects request bodies over the limit (default 16 KB).
  The API only ever receives small JSON - never images or video.
- OriginCheck: CSRF defence in depth for state-changing requests.
"""

import logging
import time
import uuid

from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from app.errors import BodyTooLarge

log = logging.getLogger("ergoai.access")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"cache-control", b"no-store"),
    (b"x-frame-options", b"DENY"),
]


def _error(code: str, message: str, status: int) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


class RequestContext:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        request_id = uuid.uuid4().hex[:16]
        scope.setdefault("state", {})["request_id"] = request_id
        started = time.perf_counter()
        status_holder = {"status": 500}

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
                headers = list(message.get("headers", []))
                headers.extend(SECURITY_HEADERS)
                headers.append((b"x-request-id", request_id.encode()))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            # Never log bodies, cookies or query strings: they can hold
            # passwords or personal data. user_id is set by the auth dependency.
            user_id = scope["state"].get("user_id", "-")
            log.info("%s %s %s %.0fms user=%s id=%s", scope["method"], scope["path"],
                     status_holder["status"], (time.perf_counter() - started) * 1000,
                     user_id, request_id)


class BodySizeLimit:
    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        length = Headers(scope=scope).get("content-length")
        if length is not None and length.isdigit() and int(length) > self.max_bytes:
            return await _error("body_too_large", "The request body is too large.", 413)(scope, receive, send)

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise BodyTooLarge()  # handled by the app's exception handler
            return message

        await self.app(scope, limited_receive, send)


class OriginCheck:
    """
    Rejects state-changing requests that a browser marks as coming from
    another site. Session cookies are SameSite=Lax, which already stops
    most cross-site POSTs; this is a second, independent layer.

    Requests without Origin/Sec-Fetch-Site (curl, tests, server-to-server)
    pass: they cannot carry a victim's browser cookies.
    """

    def __init__(self, app, allowed_origins: tuple[str, ...]):
        self.app = app
        self.allowed = set(allowed_origins)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in SAFE_METHODS:
            return await self.app(scope, receive, send)

        headers = Headers(scope=scope)
        origin = headers.get("origin")
        fetch_site = headers.get("sec-fetch-site")

        if fetch_site == "cross-site" or (origin is not None and origin.rstrip("/") not in self.allowed):
            return await _error("origin_not_allowed",
                                "This request came from a site that is not allowed.", 403)(scope, receive, send)

        await self.app(scope, receive, send)
