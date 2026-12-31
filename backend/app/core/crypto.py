import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_SIZE = 12


class SessionEncryptionError(Exception):
    """Raised when encrypting/decrypting sensitive session material fails."""


def _decode_key(key_b64: str) -> bytes:
    if not key_b64 or key_b64.startswith("CHANGE_ME"):
        raise SessionEncryptionError(
            "SESSION_ENCRYPTION_KEY is not configured with a valid base64 32-byte key."
        )
    try:
        key = base64.b64decode(key_b64, validate=True)
    except Exception as exc:
        raise SessionEncryptionError("SESSION_ENCRYPTION_KEY must be valid base64.") from exc
    if len(key) != 32:
        raise SessionEncryptionError("SESSION_ENCRYPTION_KEY must decode to exactly 32 bytes (AES-256).")
    return key


def encrypt_secret(plaintext: str, key_b64: str, key_version: str = "v1") -> str:
    """Encrypt plaintext using AES-256-GCM with a unique 96-bit random nonce."""
    key = _decode_key(key_b64)
    nonce = os.urandom(NONCE_SIZE)
    aad = key_version.encode("utf-8")
    ciphertext = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), aad)
    payload = base64.b64encode(nonce + ciphertext).decode("ascii")
    return f"{key_version}:{payload}"


def decrypt_secret(token: str, key_b64: str) -> str:
    """Decrypt an AES-256-GCM envelope produced by encrypt_secret."""
    key = _decode_key(key_b64)
    try:
        key_version, payload_b64 = token.split(":", 1)
        raw = base64.b64decode(payload_b64, validate=True)
        if len(raw) <= NONCE_SIZE:
            raise SessionEncryptionError("Encrypted payload is truncated.")
        nonce = raw[:NONCE_SIZE]
        ciphertext = raw[NONCE_SIZE:]
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, key_version.encode("utf-8"))
        return plaintext.decode("utf-8")
    except (ValueError, InvalidTag, UnicodeDecodeError) as exc:
        raise SessionEncryptionError("Failed to decrypt session material (corrupt data or wrong key).") from exc


def mask_phone(phone: str) -> str:
    """Return a masked phone number keeping only country prefix and last 2 digits."""
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) <= 4:
        return "***"
    return f"+{digits[:2]}{'*' * max(len(digits) - 4, 2)}{digits[-2:]}"
