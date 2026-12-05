"""Structured logging configuration with automatic secret redaction."""

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

from app.core.constants import SENSITIVE_FIELD_MARKERS


def redact_sensitive_data(data: Any) -> Any:
    """Recursively redact secrets, tokens, and credentials from log payloads."""
    if isinstance(data, dict):
        sanitized: dict[str, Any] = {}
        for key, value in data.items():
            lower_key = str(key).lower()
            if any(marker in lower_key for marker in SENSITIVE_FIELD_MARKERS):
                sanitized[key] = "***REDACTED***"
            else:
                sanitized[key] = redact_sensitive_data(value)
        return sanitized
    if isinstance(data, list):
        return [redact_sensitive_data(item) for item in data]
    if isinstance(data, str):
        for prefix in ("ghp_", "github_pat_", "sk-", "mongodb+srv://", "Bearer "):
            if prefix in data and len(data) > len(prefix) + 4:
                return "***REDACTED_CREDENTIAL***"
    return data


class JsonFormatter(logging.Formatter):
    """Structured JSON formatter suitable for production observability."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            payload["context"] = redact_sensitive_data(extra_fields)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with structured JSON output."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root.handlers.clear()
    root.addHandler(handler)

    # Quiet noisy third-party loggers unless warning+
    for noisy in ("uvicorn.access", "httpx", "httpcore", "pymongo"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a named module logger."""
    return logging.getLogger(name)
