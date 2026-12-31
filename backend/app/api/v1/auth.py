from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import (
    CSRF_COOKIE_NAME,
    get_client_ip,
    get_current_user,
    require_csrf,
)
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_password, verify_password
from app.models.user import User, UserSession
from app.schemas.auth import (
    AuthSessionResponse,
    AuthStatusResponse,
    ChangePasswordRequest,
    LoginRequest,
    MessageResponse,
    SetupRequest,
    UserPublic,
)
from app.services.audit import record_audit_event
from app.services.auth import (
    authenticate_user,
    create_owner_account,
    create_session,
    get_active_session_by_token,
    has_owner_account,
    revoke_other_sessions,
    revoke_session,
)
from app.services.rate_limit import check_rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(response: Response, *, raw_session: str, raw_csrf: str) -> None:
    settings = get_settings()
    max_age = settings.session_ttl_hours * 3600
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session,
        max_age=max_age,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=raw_csrf,
        max_age=max_age,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")


@router.get("/status", response_model=AuthStatusResponse)
def auth_status(request: Request, db: Session = Depends(get_db)) -> AuthStatusResponse:
    settings = get_settings()
    initialized = has_owner_account(db)
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        return AuthStatusResponse(initialized=initialized, authenticated=False)

    session = get_active_session_by_token(db, raw_token)
    if session is None:
        return AuthStatusResponse(initialized=initialized, authenticated=False)

    user = db.get(User, session.owner_id)
    if user is None or not user.is_active:
        return AuthStatusResponse(initialized=initialized, authenticated=False)

    return AuthStatusResponse(
        initialized=initialized,
        authenticated=True,
        user=UserPublic.model_validate(user),
        csrf_token=request.cookies.get(CSRF_COOKIE_NAME),
    )


@router.post("/setup", response_model=AuthSessionResponse, status_code=status.HTTP_201_CREATED)
def setup_owner(
    payload: SetupRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    ip = get_client_ip(request) or "unknown"
    check_rate_limit("auth_setup", ip, max_attempts=10, window_seconds=300)

    if has_owner_account(db):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Owner account has already been initialized.",
        )

    try:
        user = create_owner_account(db, email=payload.email, password=payload.password)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Owner account has already been initialized.",
        ) from exc

    created = create_session(
        db,
        owner_id=user.id,
        ip_address=ip,
        user_agent=request.headers.get("User-Agent"),
    )
    _set_auth_cookies(
        response,
        raw_session=created.raw_session_token,
        raw_csrf=created.raw_csrf_token,
    )
    record_audit_event(
        db,
        action="auth.setup",
        owner_id=user.id,
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip,
    )
    return AuthSessionResponse(
        user=UserPublic.model_validate(user),
        csrf_token=created.raw_csrf_token,
    )


@router.post("/login", response_model=AuthSessionResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    ip = get_client_ip(request) or "unknown"
    check_rate_limit("auth_login", ip, max_attempts=10, window_seconds=300)

    user = authenticate_user(db, email=payload.email, password=payload.password)
    if user is None:
        record_audit_event(
            db,
            action="auth.login_failed",
            ip_address=ip,
            details={"email": payload.email.strip().lower()},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    created = create_session(
        db,
        owner_id=user.id,
        ip_address=ip,
        user_agent=request.headers.get("User-Agent"),
    )
    _set_auth_cookies(
        response,
        raw_session=created.raw_session_token,
        raw_csrf=created.raw_csrf_token,
    )
    record_audit_event(
        db,
        action="auth.login",
        owner_id=user.id,
        resource_type="user_session",
        resource_id=str(created.session.id),
        ip_address=ip,
    )
    return AuthSessionResponse(
        user=UserPublic.model_validate(user),
        csrf_token=created.raw_csrf_token,
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> MessageResponse:
    revoke_session(db, session)
    _clear_auth_cookies(response)
    record_audit_event(
        db,
        action="auth.logout",
        owner_id=session.owner_id,
        resource_type="user_session",
        resource_id=str(session.id),
        ip_address=get_client_ip(request),
    )
    return MessageResponse(message="Logged out.")


@router.get("/me", response_model=UserPublic)
def get_me(user: User = Depends(get_current_user)) -> UserPublic:
    return UserPublic.model_validate(user)


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    if not verify_password(user.password_hash, payload.current_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    user.password_hash = hash_password(payload.new_password)
    db.commit()
    revoked_count = revoke_other_sessions(db, owner_id=user.id, keep_session_id=session.id)

    record_audit_event(
        db,
        action="auth.password_changed",
        owner_id=user.id,
        resource_type="user",
        resource_id=str(user.id),
        ip_address=get_client_ip(request),
        details={"revoked_other_sessions": revoked_count},
    )
    return MessageResponse(message="Password updated and other sessions revoked.")
