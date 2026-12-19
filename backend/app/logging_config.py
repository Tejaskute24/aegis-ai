"""Structured JSON logging with query-string token redaction."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

_TOKEN_QUERY_RE = re.compile(r"([?&](?:token|access_token|api_key)=)[^&\s]+", re.IGNORECASE)


def redact_query_tokens(value: str) -> str:
    """Redact sensitive query parameters such as WebSocket tokens."""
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
        for key in ("request_id", "route", "user_id", "latency_ms", "status_code", "event"):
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
