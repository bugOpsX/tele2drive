import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import decrypt_secret, encrypt_secret, mask_phone
from app.core.security import utcnow
from app.models.telegram import TelegramAccount
from app.services.telegram.client import (
    TelegramAccountInfo,
    TelegramClientAdapter,
    TelegramPasswordNeededError,
    TelegramServiceError,
)
from app.services.telegram.login_state import PendingTelegramLogin, TelegramLoginStateStore

logger = logging.getLogger(__name__)


class TelegramConnectionManager:
    """Orchestrates Telegram auth flow, encrypted session persistence, and lifecycle."""

    def __init__(
        self,
        adapter: TelegramClientAdapter,
        state_store: TelegramLoginStateStore,
    ) -> None:
        self.adapter = adapter
        self.state_store = state_store

    def is_configured(self) -> bool:
        settings = get_settings()
        return bool(settings.telegram_api_id and settings.telegram_api_hash)

    def get_account(self, db: Session, owner_id: uuid.UUID) -> TelegramAccount | None:
        return db.scalar(select(TelegramAccount).where(TelegramAccount.owner_id == owner_id))

    def get_login_stage(self, owner_id: uuid.UUID) -> str:
        try:
            state = self.state_store.get(owner_id)
            return state.stage if state else "none"
        except Exception:
            return "none"

    def _persist_account(
        self,
        db: Session,
        *,
        owner_id: uuid.UUID,
        phone: str,
        info: TelegramAccountInfo,
    ) -> TelegramAccount:
        settings = get_settings()
        encrypted = encrypt_secret(
            info.session_string,
            settings.session_encryption_key,
            settings.session_encryption_key_version,
        )
        now = utcnow()
        account = self.get_account(db, owner_id)
        if account is None:
            account = TelegramAccount(
                owner_id=owner_id,
                tg_user_id=info.tg_user_id,
                username=info.username,
                phone_masked=mask_phone(phone),
                encrypted_session=encrypted,
                encryption_key_version=settings.session_encryption_key_version,
                is_premium=info.is_premium,
                max_upload_bytes=info.max_upload_bytes,
                status="connected",
                last_verified_at=now,
            )
            db.add(account)
        else:
            account.tg_user_id = info.tg_user_id
            account.username = info.username
            account.phone_masked = mask_phone(phone)
            account.encrypted_session = encrypted
            account.encryption_key_version = settings.session_encryption_key_version
            account.is_premium = info.is_premium
            account.max_upload_bytes = info.max_upload_bytes
            account.status = "connected"
            account.last_verified_at = now

        db.commit()
        db.refresh(account)
        return account

    async def start_login(self, owner_id: uuid.UUID, phone: str) -> None:
        settings = get_settings()
        sent = await self.adapter.send_code(phone.strip())
        encrypted_pending = encrypt_secret(
            sent.session_string,
            settings.session_encryption_key,
            settings.session_encryption_key_version,
        )
        self.state_store.save(
            owner_id,
            PendingTelegramLogin(
                phone=phone.strip(),
                phone_code_hash=sent.phone_code_hash,
                encrypted_pending_session=encrypted_pending,
                stage="awaiting_code",
            ),
        )

    async def verify_code(
        self, db: Session, owner_id: uuid.UUID, code: str
    ) -> TelegramAccount:
        settings = get_settings()
        state = self.state_store.get(owner_id)
        if state is None:
            raise TelegramServiceError("No pending Telegram login found. Please start again.")

        pending_session = decrypt_secret(
            state.encrypted_pending_session, settings.session_encryption_key
        )
        try:
            info = await self.adapter.sign_in_with_code(
                session_string=pending_session,
                phone=state.phone,
                code=code.strip(),
                phone_code_hash=state.phone_code_hash,
            )
        except TelegramPasswordNeededError:
            state.stage = "awaiting_2fa"
            self.state_store.save(owner_id, state)
            raise

        account = self._persist_account(db, owner_id=owner_id, phone=state.phone, info=info)
        self.state_store.clear(owner_id)
        return account

    async def verify_2fa(
        self, db: Session, owner_id: uuid.UUID, password: str
    ) -> TelegramAccount:
        settings = get_settings()
        state = self.state_store.get(owner_id)
        if state is None or state.stage != "awaiting_2fa":
            raise TelegramServiceError("Two-factor authentication is not currently pending.")

        pending_session = decrypt_secret(
            state.encrypted_pending_session, settings.session_encryption_key
        )
        info = await self.adapter.sign_in_with_password(
            session_string=pending_session,
            password=password,
        )
        account = self._persist_account(db, owner_id=owner_id, phone=state.phone, info=info)
        self.state_store.clear(owner_id)
        return account

    async def refresh_limits(self, db: Session, owner_id: uuid.UUID) -> TelegramAccount:
        settings = get_settings()
        account = self.get_account(db, owner_id)
        if account is None:
            raise TelegramServiceError("No Telegram account is connected.")
        session_string = decrypt_secret(account.encrypted_session, settings.session_encryption_key)
        info = await self.adapter.inspect_account(session_string=session_string)
        account.is_premium = info.is_premium
        account.max_upload_bytes = info.max_upload_bytes
        account.username = info.username
        account.last_verified_at = utcnow()
        account.status = "connected"
        db.commit()
        db.refresh(account)
        return account

    async def disconnect(self, db: Session, owner_id: uuid.UUID) -> None:
        settings = get_settings()
        self.state_store.clear(owner_id)
        account = self.get_account(db, owner_id)
        if account is None:
            return
        try:
            session_string = decrypt_secret(account.encrypted_session, settings.session_encryption_key)
            await self.adapter.log_out(session_string=session_string)
        except Exception as exc:
            logger.warning("Remote Telegram log_out failed during disconnect: %s", exc)
        db.delete(account)
        db.commit()
