import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models.audit import AuditLog

_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "current_password",
        "new_password",
        "password_hash",
        "secret",
        "token",
        "session_token",
        "csrf_token",
        "api_hash",
        "session_string",
        "encrypted_session",
    }
)


def _sanitize_details(details: dict[str, Any] | None) -> dict[str, Any] | None:
    if details is None:
        return None
    sanitized: dict[str, Any] = {}
    for key, value in details.items():
        if key.lower() in _SENSITIVE_KEYS:
            sanitized[key] = "[REDACTED]"
        else:
            sanitized[key] = value
    return sanitized


def record_audit_event(
    db: Session,
    *,
    action: str,
    owner_id: uuid.UUID | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        owner_id=owner_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        details=_sanitize_details(details),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
