import uuid
from dataclasses import dataclass
from datetime import timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    generate_token,
    hash_password,
    hash_token,
    needs_rehash,
    session_expiry,
    utcnow,
    verify_password,
)
from app.models.settings import OwnerSettings
from app.models.user import User, UserSession


@dataclass(frozen=True)
class CreatedSession:
    session: UserSession
    raw_session_token: str
    raw_csrf_token: str


def has_owner_account(db: Session) -> bool:
    count = db.scalar(select(func.count(User.id))) or 0
    return count > 0


def create_owner_account(db: Session, *, email: str, password: str) -> User:
    normalized_email = email.strip().lower()
    settings = get_settings()
    user = User(
        email=normalized_email,
        password_hash=hash_password(password),
        role="owner",
        is_active=True,
    )
    db.add(user)
    db.flush()

    owner_settings = OwnerSettings(
        owner_id=user.id,
        preferred_chunk_bytes=settings.default_chunk_size_bytes,
        staging_retention_minutes=settings.staging_retention_minutes,
        theme_preference="system",
        max_concurrent_transfers=2,
    )
    db.add(owner_settings)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, *, email: str, password: str) -> User | None:
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not user.is_active:
        return None
    if not verify_password(user.password_hash, password):
        return None
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        db.commit()
    return user


def create_session(
    db: Session,
    *,
    owner_id: uuid.UUID,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> CreatedSession:
    settings = get_settings()
    raw_session_token = generate_token(32)
    raw_csrf_token = generate_token(32)
    session = UserSession(
        owner_id=owner_id,
        token_hash=hash_token(raw_session_token),
        csrf_token_hash=hash_token(raw_csrf_token),
        ip_address=ip_address,
        user_agent=user_agent[:512] if user_agent else None,
        expires_at=session_expiry(settings.session_ttl_hours),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return CreatedSession(
        session=session,
        raw_session_token=raw_session_token,
        raw_csrf_token=raw_csrf_token,
    )


def get_active_session_by_token(db: Session, raw_token: str) -> UserSession | None:
    if not raw_token:
        return None
    token_hash = hash_token(raw_token)
    session = db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
    if session is None or session.revoked_at is not None:
        return None
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= utcnow():
        return None
    return session


def revoke_session(db: Session, session: UserSession) -> None:
    session.revoked_at = utcnow()
    db.commit()


def revoke_other_sessions(
    db: Session, *, owner_id: uuid.UUID, keep_session_id: uuid.UUID
) -> int:
    stmt = (
        update(UserSession)
        .where(
            UserSession.owner_id == owner_id,
            UserSession.id != keep_session_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=utcnow())
    )
    result = db.execute(stmt)
    db.commit()
    return int(result.rowcount or 0)


def get_or_create_owner_settings(db: Session, owner_id: uuid.UUID) -> OwnerSettings:
    existing = db.get(OwnerSettings, owner_id)
    if existing is not None:
        return existing
    app_settings = get_settings()
    created = OwnerSettings(
        owner_id=owner_id,
        preferred_chunk_bytes=app_settings.default_chunk_size_bytes,
        staging_retention_minutes=app_settings.staging_retention_minutes,
        theme_preference="system",
        max_concurrent_transfers=2,
    )
    db.add(created)
    db.commit()
    db.refresh(created)
    return created
