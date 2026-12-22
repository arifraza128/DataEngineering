"""Structured JSON logger with automatic secret and PII redaction (Phase 20)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

REDACTED_KEYS = {
    "password",
    "secret",
    "token",
    "api_key",
    "app_key",
    "aws_secret_access_key",
    "resume_text",
    "resumetext",
    "authorization",
}


def redact_sensitive_fields(payload: dict[str, Any]) -> dict[str, Any]:
    """Recursively mask credentials, tokens, and resume contents before logging."""
    cleaned: dict[str, Any] = {}
    for k, v in payload.items():
        if k.lower() in REDACTED_KEYS or any(
            tok in k.lower() for tok in ("secret", "password", "api_key", "app_key", "token")
        ):
            cleaned[k] = "***REDACTED***"
        elif isinstance(v, dict):
            cleaned[k] = redact_sensitive_fields(v)
        else:
            cleaned[k] = v
    return cleaned


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        base: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra = getattr(record, "extra_data", None)
        if isinstance(extra, dict):
            base["data"] = redact_sensitive_fields(extra)
        return json.dumps(base, default=str)


def get_pipeline_logger(name: str = "job_master.pipeline", level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    return logger
