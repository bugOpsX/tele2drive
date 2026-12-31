import base64
import os

import pytest

from app.core.crypto import SessionEncryptionError, decrypt_secret, encrypt_secret, mask_phone
from app.services.telegram.limits import (
    DEFAULT_PREMIUM_MAX_PARTS,
    DEFAULT_STANDARD_MAX_PARTS,
    MTPROTO_PART_BYTES,
    compute_max_upload_bytes,
)


def _gen_key() -> str:
    return base64.b64encode(os.urandom(32)).decode("ascii")


def test_aes_gcm_roundtrip_and_unique_nonce() -> None:
    key = _gen_key()
    secret = "1BVtsOHwBu-mock-telethon-string-session"
    c1 = encrypt_secret(secret, key, "v1")
    c2 = encrypt_secret(secret, key, "v1")
    assert c1 != c2
    assert c1.startswith("v1:")
    assert secret not in c1
    assert decrypt_secret(c1, key) == secret
    assert decrypt_secret(c2, key) == secret


def test_aes_gcm_rejects_wrong_key_and_tampering() -> None:
    key1 = _gen_key()
    key2 = _gen_key()
    token = encrypt_secret("secret-session", key1, "v1")
    with pytest.raises(SessionEncryptionError):
        decrypt_secret(token, key2)
    tampered = token[:-2] + ("AA" if token[-2:] != "AA" else "BB")
    with pytest.raises(SessionEncryptionError):
        decrypt_secret(tampered, key1)


def test_invalid_encryption_key_rejected() -> None:
    with pytest.raises(SessionEncryptionError):
        encrypt_secret("x", "CHANGE_ME_TO_BASE64_32_BYTE_KEY")
    with pytest.raises(SessionEncryptionError):
        encrypt_secret("x", base64.b64encode(b"short").decode())


def test_mask_phone() -> None:
    assert mask_phone("+15551234567") == "+15*******67"
    assert mask_phone("123") == "***"


def test_compute_max_upload_bytes() -> None:
    assert compute_max_upload_bytes(is_premium=False) == DEFAULT_STANDARD_MAX_PARTS * MTPROTO_PART_BYTES
    assert compute_max_upload_bytes(is_premium=True) == DEFAULT_PREMIUM_MAX_PARTS * MTPROTO_PART_BYTES
    assert (
        compute_max_upload_bytes(is_premium=False, app_config={"upload_max_fileparts_default": 4200})
        == 4200 * MTPROTO_PART_BYTES
    )
