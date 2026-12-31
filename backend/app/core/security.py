import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id with library-recommended parameters."""
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _password_hasher.check_needs_rehash(password_hash)


def generate_token(nbytes: int = 32) -> str:
    """Generate a URL-safe cryptographically random opaque token (256 bits default)."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    """Hash an opaque session or CSRF token using SHA-256 before DB storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def verify_token_hash(raw_token: str, expected_hash: str) -> bool:
    """Constant-time verification of a raw token against its stored SHA-256 hash."""
    if not raw_token or not expected_hash:
        return False
    return hmac.compare_digest(hash_token(raw_token), expected_hash)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def session_expiry(ttl_hours: int) -> datetime:
    return utcnow() + timedelta(hours=ttl_hours)
