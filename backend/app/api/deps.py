from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import verify_token_hash
from app.models.user import User, UserSession
from app.services.auth import get_active_session_by_token

CSRF_HEADER_NAME = "X-CSRF-Token"
CSRF_COOKIE_NAME = "tdrive_csrf"


def get_client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Real-IP")
    if forwarded:
        return forwarded.strip()[:64]
    if request.client:
        return request.client.host[:64]
    return None


def get_current_session(
    request: Request,
    db: Session = Depends(get_db),
) -> UserSession:
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    session = get_active_session_by_token(db, raw_token)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid.",
        )
    return session


def get_current_user(
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, session.owner_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account inactive or not found.",
        )
    return user


def require_csrf(
    request: Request,
    session: UserSession = Depends(get_current_session),
) -> UserSession:
    csrf_header = request.headers.get(CSRF_HEADER_NAME, "")
    if not verify_token_hash(csrf_header, session.csrf_token_hash):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token.",
        )
    return session
