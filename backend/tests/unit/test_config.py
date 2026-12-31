import logging

import pytest

from app.core.config import Settings
from app.core.logging import JsonLogFormatter, SecretRedactingFilter


def test_cors_rejects_wildcard() -> None:
    settings = Settings(cors_allowed_origins="*")
    with pytest.raises(ValueError, match="must not contain"):
        _ = settings.cors_origins_list


def test_cors_parses_explicit_origins() -> None:
    settings = Settings(cors_allowed_origins="http://localhost:5173, https://drive.example.com")
    assert settings.cors_origins_list == ["http://localhost:5173", "https://drive.example.com"]


def test_empty_telegram_api_id_becomes_none() -> None:
    settings = Settings(telegram_api_id="")  # type: ignore[arg-type]
    assert settings.telegram_api_id is None


def test_secret_redacting_filter() -> None:
    flt = SecretRedactingFilter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="api_hash=supersecretvalue password=mysecret",
        args=(),
        exc_info=None,
    )
    assert flt.filter(record) is True
    assert "supersecretvalue" not in record.msg
    assert "mysecret" not in record.msg
    assert "[REDACTED]" in record.msg


def test_json_formatter_redacts_percent_formatted_args() -> None:
    formatter = JsonLogFormatter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="token=%s password=%s",
        args=("raw-token-123", "raw-pass-456"),
        exc_info=None,
    )
    rendered = formatter.format(record)
    assert "raw-token-123" not in rendered
    assert "raw-pass-456" not in rendered
    assert "[REDACTED]" in rendered
