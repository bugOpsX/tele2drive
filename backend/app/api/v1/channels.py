import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_csrf
from app.api.v1.telegram import get_telegram_manager
from app.core.crypto import SessionEncryptionError
from app.core.database import get_db
from app.models.user import User, UserSession
from app.schemas.auth import MessageResponse
from app.schemas.channel import (
    ChannelConnectRequest,
    ChannelCreateRequest,
    StorageChannelPublic,
)
from app.services.audit import record_audit_event
from app.services.channels import (
    ChannelValidationError,
    connect_storage_channel,
    create_storage_channel,
    detach_channel,
    list_channels,
    set_default_channel,
    verify_storage_channel,
)
from app.services.telegram.client import TelegramFloodWaitError, TelegramServiceError
from app.services.telegram.manager import TelegramConnectionManager

router = APIRouter(prefix="/channels", tags=["channels"])


@router.get("", response_model=list[StorageChannelPublic])
def get_channels(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[StorageChannelPublic]:
    return [StorageChannelPublic.model_validate(c) for c in list_channels(db, user.id)]


@router.post("/create", response_model=StorageChannelPublic, status_code=status.HTTP_201_CREATED)
async def create_channel(
    payload: ChannelCreateRequest,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: TelegramConnectionManager = Depends(get_telegram_manager),
) -> StorageChannelPublic:
    try:
        channel = await create_storage_channel(
            db,
            owner_id=user.id,
            title=payload.title,
            about=payload.about,
            manager=manager,
        )
    except TelegramFloodWaitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except TelegramServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except SessionEncryptionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    record_audit_event(
        db,
        action="channel.created",
        owner_id=user.id,
        resource_type="storage_channel",
        resource_id=str(channel.id),
        ip_address=get_client_ip(request),
        details={"title": channel.title, "is_active_default": channel.is_active_default},
    )
    return StorageChannelPublic.model_validate(channel)


@router.post("/connect", response_model=StorageChannelPublic)
async def connect_channel(
    payload: ChannelConnectRequest,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: TelegramConnectionManager = Depends(get_telegram_manager),
) -> StorageChannelPublic:
    try:
        channel = await connect_storage_channel(
            db,
            owner_id=user.id,
            identifier=payload.identifier,
            manager=manager,
        )
    except ChannelValidationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except TelegramFloodWaitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except TelegramServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except SessionEncryptionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    record_audit_event(
        db,
        action="channel.connected",
        owner_id=user.id,
        resource_type="storage_channel",
        resource_id=str(channel.id),
        ip_address=get_client_ip(request),
        details={"title": channel.title, "is_active_default": channel.is_active_default},
    )
    return StorageChannelPublic.model_validate(channel)


@router.post("/{channel_id}/set-default", response_model=StorageChannelPublic)
def mark_default_channel(
    channel_id: uuid.UUID,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StorageChannelPublic:
    channel = set_default_channel(db, owner_id=user.id, channel_id=channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found.")
    record_audit_event(
        db,
        action="channel.set_default",
        owner_id=user.id,
        resource_type="storage_channel",
        resource_id=str(channel.id),
        ip_address=get_client_ip(request),
    )
    return StorageChannelPublic.model_validate(channel)


@router.post("/{channel_id}/verify", response_model=StorageChannelPublic)
async def verify_channel(
    channel_id: uuid.UUID,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: TelegramConnectionManager = Depends(get_telegram_manager),
) -> StorageChannelPublic:
    try:
        channel = await verify_storage_channel(
            db, owner_id=user.id, channel_id=channel_id, manager=manager
        )
    except TelegramServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except SessionEncryptionError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found.")
    record_audit_event(
        db,
        action="channel.verified",
        owner_id=user.id,
        resource_type="storage_channel",
        resource_id=str(channel.id),
        ip_address=get_client_ip(request),
        details={"permission_status": channel.permission_status},
    )
    return StorageChannelPublic.model_validate(channel)


@router.delete("/{channel_id}", response_model=MessageResponse)
def delete_channel(
    channel_id: uuid.UUID,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    removed = detach_channel(db, owner_id=user.id, channel_id=channel_id)
    if not removed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found.")
    record_audit_event(
        db,
        action="channel.detached",
        owner_id=user.id,
        resource_type="storage_channel",
        resource_id=str(channel_id),
        ip_address=get_client_ip(request),
    )
    return MessageResponse(message="Channel detached from Telegram Drive. Telegram messages were not deleted.")
