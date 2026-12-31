import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

_SECRET_PATTERN = re.compile(
    r"(api_hash|password|secret|token|session_string|encrypted_session|authorization)"
    r"([\"']?\s*[:=]\s*[\"']?)([^\s,\"'}\]]+)",
    re.IGNORECASE,
)


def redact_secrets(text: str) -> str:
    """Redacts obvious secret key/value pairs from log strings."""
    return _SECRET_PATTERN.sub(r"\1\2[REDACTED]", text)


class SecretRedactingFilter(logging.Filter):
    """Redacts obvious secret key/value pairs from formatted log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        return True


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(level.upper())
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    handler.addFilter(SecretRedactingFilter())
    root.handlers = [handler]
