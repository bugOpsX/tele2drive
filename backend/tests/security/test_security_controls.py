from app.core.security import (
    generate_token,
    hash_password,
    hash_token,
    verify_password,
    verify_token_hash,
)
from app.services.audit import _sanitize_details
from app.services.uploads import UploadValidationError, sanitize_filename
import pytest


def test_argon2id_password_hashing() -> None:
    pw = "SuperSecret!Password#99"
    digest = hash_password(pw)
    assert digest.startswith("$argon2id$")
    assert pw not in digest
    assert verify_password(digest, pw) is True
    assert verify_password(digest, "wrong") is False
    assert verify_password("not-a-valid-hash", pw) is False


def test_opaque_token_hashing_and_constant_time_verify() -> None:
    raw = generate_token()
    digest = hash_token(raw)
    assert raw != digest
    assert len(digest) == 64
    assert verify_token_hash(raw, digest) is True
    assert verify_token_hash("wrong", digest) is False
    assert verify_token_hash("", digest) is False


def test_audit_details_redacts_sensitive_keys() -> None:
    cleaned = _sanitize_details(
        {
            "email": "owner@example.com",
            "password": "leak",
            "api_hash": "leak",
            "session_string": "leak",
            "csrf_token": "leak",
            "updated_fields": ["theme_preference"],
        }
    )
    assert cleaned is not None
    assert cleaned["email"] == "owner@example.com"
    assert cleaned["updated_fields"] == ["theme_preference"]
    for key in ("password", "api_hash", "session_string", "csrf_token"):
        assert cleaned[key] == "[REDACTED]"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("../../etc/passwd", "passwd"),
        ("..\\..\\secret.txt", "secret.txt"),
        ("normal\x00file.pdf", "normalfile.pdf"),
        ("report\r\nInjected: header.bin", "reportInjected: header.bin"),
    ],
)
def test_sanitize_filename_blocks_traversal_and_control_chars(raw: str, expected: str) -> None:
    assert sanitize_filename(raw) == expected


@pytest.mark.parametrize("bad_name", ["", "   ", ".", "..", "\x00\x01"])
def test_sanitize_filename_rejects_empty(bad_name: str) -> None:
    with pytest.raises(UploadValidationError):
        sanitize_filename(bad_name)
