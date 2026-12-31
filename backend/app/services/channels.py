import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import decrypt_secret
from app.core.security import utcnow
from app.models.channel import StorageChannel
from app.models.telegram import TelegramAccount
from app.services.telegram.client import TelegramServiceError
from app.services.telegram.manager import TelegramConnectionManager


class ChannelValidationError(Exception):
    """Raised when a channel cannot be connected due to privacy or permission rules."""


def _require_connected_account(db: Session, owner_id: uuid.UUID) -> tuple[TelegramAccount, str]:
    settings = get_settings()
    account = db.scalar(select(TelegramAccount).where(TelegramAccount.owner_id == owner_id))
    if account is None or account.status != "connected":
        raise TelegramServiceError("Connect your Telegram account before managing channels.")
    session_string = decrypt_secret(account.encrypted_session, settings.session_encryption_key)
    return account, session_string


def list_channels(db: Session, owner_id: uuid.UUID) -> list[StorageChannel]:
    stmt = (
        select(StorageChannel)
        .where(StorageChannel.owner_id == owner_id)
        .order_by(StorageChannel.is_active_default.desc(), StorageChannel.created_at.asc())
    )
    return list(db.scalars(stmt).all())


def _has_any_channel(db: Session, owner_id: uuid.UUID) -> bool:
    count = (
        db.scalar(select(func.count(StorageChannel.id)).where(StorageChannel.owner_id == owner_id))
        or 0
    )
    return count > 0


async def create_storage_channel(
    db: Session,
    *,
    owner_id: uuid.UUID,
    title: str,
    about: str,
    manager: TelegramConnectionManager,
) -> StorageChannel:
    account, session_string = _require_connected_account(db, owner_id)
    info = await manager.adapter.create_private_channel(
        session_string=session_string,
        title=title.strip(),
        about=about.strip(),
    )
    is_first = not _has_any_channel(db, owner_id)
    channel = StorageChannel(
        owner_id=owner_id,
        telegram_account_id=account.id,
        tg_channel_id=info.tg_channel_id,
        tg_access_hash=info.tg_access_hash,
        title=info.title,
        is_private=True,
        is_active_default=is_first,
        permission_status="verified",
        verified_at=utcnow(),
    )
    db.add(channel)
    db.commit()
    db.refresh(channel)
    return channel


async def connect_storage_channel(
    db: Session,
    *,
    owner_id: uuid.UUID,
    identifier: str,
    manager: TelegramConnectionManager,
) -> StorageChannel:
    account, session_string = _require_connected_account(db, owner_id)
    info = await manager.adapter.inspect_channel(
        session_string=session_string,
        identifier=identifier.strip(),
    )
    if not info.is_private:
        raise ChannelValidationError("Only private Telegram channels may be used for storage.")
    if not info.can_post:
        raise ChannelValidationError(
            "You do not have permission to post messages in this channel."
        )

    existing = db.scalar(
        select(StorageChannel).where(
            StorageChannel.owner_id == owner_id,
            StorageChannel.tg_channel_id == info.tg_channel_id,
        )
    )
    if existing is not None:
        existing.title = info.title
        existing.tg_access_hash = info.tg_access_hash
        existing.is_private = info.is_private
        existing.permission_status = "verified"
        existing.verified_at = utcnow()
        db.commit()
        db.refresh(existing)
        return existing

    is_first = not _has_any_channel(db, owner_id)
    channel = StorageChannel(
        owner_id=owner_id,
        telegram_account_id=account.id,
        tg_channel_id=info.tg_channel_id,
        tg_access_hash=info.tg_access_hash,
        title=info.title,
        is_private=True,
        is_active_default=is_first,
        permission_status="verified",
        verified_at=utcnow(),
    )
    db.add(channel)
    db.commit()
    db.refresh(channel)
    return channel


def set_default_channel(
    db: Session, *, owner_id: uuid.UUID, channel_id: uuid.UUID
) -> StorageChannel | None:
    target = db.scalar(
        select(StorageChannel).where(
            StorageChannel.id == channel_id, StorageChannel.owner_id == owner_id
        )
    )
    if target is None:
        return None
    db.execute(
        update(StorageChannel)
        .where(StorageChannel.owner_id == owner_id)
        .values(is_active_default=False)
    )
    target.is_active_default = True
    db.commit()
    db.refresh(target)
    return target


async def verify_storage_channel(
    db: Session,
    *,
    owner_id: uuid.UUID,
    channel_id: uuid.UUID,
    manager: TelegramConnectionManager,
) -> StorageChannel | None:
    target = db.scalar(
        select(StorageChannel).where(
            StorageChannel.id == channel_id, StorageChannel.owner_id == owner_id
        )
    )
    if target is None:
        return None

    _, session_string = _require_connected_account(db, owner_id)
    try:
        info = await manager.adapter.inspect_channel(
            session_string=session_string,
            identifier=str(target.tg_channel_id),
        )
        target.title = info.title
        target.is_private = info.is_private
        if not info.is_private:
            target.permission_status = "public_not_allowed"
        elif not info.can_post:
            target.permission_status = "insufficient_permissions"
        else:
            target.permission_status = "verified"
    except TelegramServiceError:
        target.permission_status = "inaccessible"

    target.verified_at = utcnow()
    db.commit()
    db.refresh(target)
    return target


def detach_channel(db: Session, *, owner_id: uuid.UUID, channel_id: uuid.UUID) -> bool:
    target = db.scalar(
        select(StorageChannel).where(
            StorageChannel.id == channel_id, StorageChannel.owner_id == owner_id
        )
    )
    if target is None:
        return False
    db.delete(target)
    db.commit()
    return True
