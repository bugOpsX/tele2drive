from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_csrf
from app.core.crypto import SessionEncryptionError
from app.core.database import get_db
from app.models.telegram import TelegramAccount
from app.models.user import User, UserSession
from app.schemas.auth import MessageResponse
from app.schemas.telegram import (
    TelegramAccountPublic,
    TelegramAuthStepResponse,
    TelegramStartRequest,
    TelegramStatusResponse,
    TelegramVerify2FARequest,
    TelegramVerifyCodeRequest,
)
from app.services.audit import record_audit_event
from app.services.rate_limit import check_rate_limit
from app.services.telegram.client import (
    TelegramCodeExpiredError,
    TelegramFloodWaitError,
    TelegramInvalidCodeError,
    TelegramInvalidPasswordError,
    TelegramNotConfiguredError,
    TelegramPasswordNeededError,
    TelegramServiceError,
    TelethonClientAdapter,
)
from app.services.telegram.login_state import TelegramLoginStateStore
from app.services.telegram.manager import TelegramConnectionManager

router = APIRouter(prefix="/telegram", tags=["telegram"])


def get_telegram_manager() -> TelegramConnectionManager:
    return TelegramConnectionManager(
        adapter=TelethonClientAdapter(),
        state_store=TelegramLoginStateStore(),
    )


def _to_public(account: TelegramAccount) -> TelegramAccountPublic:
    return TelegramAccountPublic(
        id=account.id,
        tg_user_id=account.tg_user_id,
        username=account.username,
        phone_masked=account.phone_masked,
        is_premium=account.is_premium,
        max_upload_bytes=account.max_upload_bytes,
        status=account.status,
        last_verified_at=account.last_verified_at,
    )


@router.get("/status", response_model=TelegramStatusResponse)
def telegram_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: TelegramConnectionManager = Depends(get_telegram_manager),
) -> TelegramStatusResponse:
    account = manager.get_account(db, user.id)
    stage = manager.get_login_stage(user.id)
    return TelegramStatusResponse(
        configured=manager.is_configured(),
        connected=account is not None and account.status == "connected",
        login_stage=stage if stage in ("awaiting_code", "awaiting_2fa") else "none",  # type: ignore[arg-type]
        account=_to_public(account) if account else None,
    )


@router.post("/auth/start", response_model=TelegramAuthStepResponse)
async def telegram_auth_start(
    payload: TelegramStartRequest,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: TelegramConnectionManager = Depends(get_telegram_manager),
) -> TelegramAuthStepResponse:
    check_rate_limit("tg_auth_start", str(user.id), max_attempts=5, window_seconds=300)
    try:
        await manager.start_login(user.id, payload.phone)
    except (TelegramNotConfiguredError, SessionEncryptionError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except TelegramFloodWaitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except TelegramServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_event(
        db,
        action="telegram.auth_started",
        owner_id=user.id,
        ip_address=get_client_ip(request),
    )
    return TelegramAuthStepResponse(
        status="awaiting_code",
        message="Login code requested. Enter the code sent by Telegram.",
    )


@router.post("/auth/verify-code", response_model=TelegramAuthStepResponse)
async def telegram_verify_code(
    payload: TelegramVerifyCodeRequest,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: TelegramConnectionManager = Depends(get_telegram_manager),
) -> TelegramAuthStepResponse:
    check_rate_limit("tg_auth_code", str(user.id), max_attempts=10, window_seconds=300)
    try:
        account = await manager.verify_code(db, user.id, payload.code)
    except TelegramPasswordNeededError:
        return TelegramAuthStepResponse(
            status="awaiting_2fa",
            message="Two-factor authentication is enabled. Enter your Telegram 2FA password.",
        )
    except (TelegramInvalidCodeError, TelegramCodeExpiredError, TelegramServiceError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except TelegramFloodWaitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except SessionEncryptionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    record_audit_event(
        db,
        action="telegram.connected",
        owner_id=user.id,
        resource_type="telegram_account",
        resource_id=str(account.id),
        ip_address=get_client_ip(request),
        details={"is_premium": account.is_premium, "max_upload_bytes": account.max_upload_bytes},
    )
    return TelegramAuthStepResponse(
        status="connected",
        message="Telegram account connected successfully.",
        account=_to_public(account),
    )


@router.post("/auth/verify-2fa", response_model=TelegramAuthStepResponse)
async def telegram_verify_2fa(
    payload: TelegramVerify2FARequest,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: TelegramConnectionManager = Depends(get_telegram_manager),
) -> TelegramAuthStepResponse:
    check_rate_limit("tg_auth_2fa", str(user.id), max_attempts=8, window_seconds=300)
    try:
        account = await manager.verify_2fa(db, user.id, payload.password)
    except (TelegramInvalidPasswordError, TelegramServiceError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except TelegramFloodWaitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except SessionEncryptionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    record_audit_event(
        db,
        action="telegram.connected",
        owner_id=user.id,
        resource_type="telegram_account",
        resource_id=str(account.id),
        ip_address=get_client_ip(request),
        details={"is_premium": account.is_premium, "max_upload_bytes": account.max_upload_bytes, "via_2fa": True},
    )
    return TelegramAuthStepResponse(
        status="connected",
        message="Telegram account connected successfully.",
        account=_to_public(account),
    )


@router.post("/refresh-limits", response_model=TelegramAccountPublic)
async def telegram_refresh_limits(
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: TelegramConnectionManager = Depends(get_telegram_manager),
) -> TelegramAccountPublic:
    try:
        account = await manager.refresh_limits(db, user.id)
    except TelegramServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except SessionEncryptionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    record_audit_event(
        db,
        action="telegram.limits_refreshed",
        owner_id=user.id,
        resource_type="telegram_account",
        resource_id=str(account.id),
        ip_address=get_client_ip(request),
        details={"is_premium": account.is_premium, "max_upload_bytes": account.max_upload_bytes},
    )
    return _to_public(account)


@router.post("/disconnect", response_model=MessageResponse)
async def telegram_disconnect(
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: TelegramConnectionManager = Depends(get_telegram_manager),
) -> MessageResponse:
    await manager.disconnect(db, user.id)
    record_audit_event(
        db,
        action="telegram.disconnected",
        owner_id=user.id,
        ip_address=get_client_ip(request),
    )
    return MessageResponse(message="Telegram account disconnected and session wiped.")
