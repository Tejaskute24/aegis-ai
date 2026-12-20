"""Structured JSON logging with ContextVar propagation and query-string token redaction."""

from __future__ import annotations

import contextvars
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

_TOKEN_QUERY_RE = re.compile(r"([?&](?:token|access_token|api_key|ticket)=)[^&\s]+", re.IGNORECASE)

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None
)
user_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("user_id", default=None)
route_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("route", default=None)


def redact_query_tokens(value: str) -> str:
    """Redact sensitive query parameters such as WebSocket tokens/tickets."""
    return _TOKEN_QUERY_RE.sub(r"\1[REDACTED]", value)


class JsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON with safe field filtering."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_query_tokens(record.getMessage()),
        }
        ctx_id = getattr(record, "request_id", None) or request_id_var.get()
        if ctx_id is not None:
            payload["request_id"] = ctx_id
        ctx_user = getattr(record, "user_id", None) or user_id_var.get()
        if ctx_user is not None:
            payload["user_id"] = ctx_user
        ctx_route = getattr(record, "route", None) or route_var.get()
        if ctx_route is not None:
            payload["route"] = redact_query_tokens(ctx_route)
        for key in ("latency_ms", "status_code", "event"):
            if hasattr(record, key):
                val = getattr(record, key)
                payload[key] = redact_query_tokens(val) if isinstance(val, str) else val
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: int = logging.INFO) -> None:
    """Configure root logger to emit structured JSON."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
