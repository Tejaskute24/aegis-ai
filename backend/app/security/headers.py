"""Security headers, request ID, and pure-ASGI per-route streaming body-size cap middleware."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.logging_config import request_id_var, route_var
from app.metrics import metrics

logger = logging.getLogger("aegis.access")

SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    "Cache-Control": "no-store",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach hardened security headers (incl. HSTS in staging/prod) to every response."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        settings = getattr(request.app.state, "settings", None)
        if settings is not None and settings.app_env in {"staging", "production"}:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=63072000; includeSubDomains"
            )
        return response


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Assign request ID, propagate ContextVars, log access line, and record metrics."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        tok_id = request_id_var.set(request_id)
        tok_route = route_var.set(request.url.path)
        start = time.monotonic()
        try:
            response = await call_next(request)
            latency_s = time.monotonic() - start
            route = request.scope.get("route")
            route_tmpl = getattr(route, "path", None) or request.url.path
            metrics.record_request(request.method, route_tmpl, response.status_code, latency_s)
            response.headers["X-Request-ID"] = request_id
            logger.info(
                "request completed",
                extra={
                    "request_id": request_id,
                    "route": route_tmpl,
                    "status_code": response.status_code,
                    "latency_ms": round(latency_s * 1000.0, 2),
                },
            )
            return response
        finally:
            request_id_var.reset(tok_id)
            route_var.reset(tok_route)


class BodySizeLimitMiddleware:
    """Pure ASGI middleware enforcing per-route byte limits on Content-Length & chunked bodies."""

    def __init__(
        self,
        app: ASGIApp,
        max_bytes: int,
        path_limits: dict[str, int] | None = None,
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.path_limits = path_limits or {}

    def _limit_for_path(self, path: str) -> int:
        for prefix, limit in self.path_limits.items():
            if path.startswith(prefix):
                return limit
        return self.max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = self._limit_for_path(str(scope.get("path", "")))
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        req_id = headers.get(b"x-request-id", b"").decode("latin-1") or str(uuid.uuid4())
        cl_raw = headers.get(b"content-length")
        if cl_raw is not None:
            try:
                if int(cl_raw.decode("latin-1")) > limit:
                    await self._send_error(
                        scope,
                        receive,
                        send,
                        413,
                        "PAYLOAD_TOO_LARGE",
                        "Request body exceeds maximum allowed size.",
                        req_id,
                    )
                    return
            except ValueError:
                await self._send_error(
                    scope,
                    receive,
                    send,
                    400,
                    "INVALID_CONTENT_LENGTH",
                    "Invalid Content-Length header.",
                    req_id,
                )
                return

        bytes_seen = 0
        exceeded = False

        async def limited_receive() -> Message:
            nonlocal bytes_seen, exceeded
            message = await receive()
            if message["type"] == "http.request":
                body = message.get("body", b"")
                bytes_seen += len(body)
                if bytes_seen > limit:
                    exceeded = True
                    raise _BodyTooLargeError()
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _BodyTooLargeError:
            if exceeded:
                await self._send_error(
                    scope,
                    receive,
                    send,
                    413,
                    "PAYLOAD_TOO_LARGE",
                    "Request body exceeds maximum allowed size.",
                    req_id,
                )

    async def _send_error(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
        status_code: int,
        code: str,
        message: str,
        request_id: str,
    ) -> None:
        resp_headers = {**SECURITY_HEADERS, "X-Request-ID": request_id}
        response: Any = JSONResponse(
            status_code=status_code,
            content={"ok": False, "error": {"code": code, "message": message}},
            headers=resp_headers,
        )
        await response(scope, receive, send)


class _BodyTooLargeError(Exception):
    """Internal signal raised when streaming request body exceeds max_bytes."""
