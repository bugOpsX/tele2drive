from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.services.telegram.limits import compute_max_upload_bytes


class TelegramServiceError(Exception):
    """Base error for Telegram integration failures with safe user-facing messages."""


class TelegramNotConfiguredError(TelegramServiceError):
    pass


class TelegramInvalidCodeError(TelegramServiceError):
    pass


class TelegramCodeExpiredError(TelegramServiceError):
    pass


class TelegramPasswordNeededError(TelegramServiceError):
    pass


class TelegramInvalidPasswordError(TelegramServiceError):
    pass


class TelegramFloodWaitError(TelegramServiceError):
    def __init__(self, seconds: int) -> None:
        self.seconds = seconds
        super().__init__(f"Telegram rate limit hit. Please wait {seconds} seconds and try again.")


@dataclass(frozen=True)
class TelegramSendCodeResult:
    phone_code_hash: str
    session_string: str


@dataclass(frozen=True)
class TelegramAccountInfo:
    tg_user_id: int
    username: str | None
    is_premium: bool
    max_upload_bytes: int
    session_string: str


@dataclass(frozen=True)
class TelegramChannelInfo:
    tg_channel_id: int
    tg_access_hash: int | None
    title: str
    is_private: bool
    can_post: bool
    can_read: bool


@dataclass(frozen=True)
class TelegramUploadResult:
    tg_message_id: int
    tg_document_id: int | None
    size_bytes: int


class TelegramClientAdapter(ABC):
    """Abstraction over Telethon MTProto client so unit/integration tests use mocks."""

    @abstractmethod
    async def send_code(self, phone: str) -> TelegramSendCodeResult:
        raise NotImplementedError

    @abstractmethod
    async def sign_in_with_code(
        self, *, session_string: str, phone: str, code: str, phone_code_hash: str
    ) -> TelegramAccountInfo:
        raise NotImplementedError

    @abstractmethod
    async def sign_in_with_password(
        self, *, session_string: str, password: str
    ) -> TelegramAccountInfo:
        raise NotImplementedError

    @abstractmethod
    async def inspect_account(self, *, session_string: str) -> TelegramAccountInfo:
        raise NotImplementedError

    @abstractmethod
    async def log_out(self, *, session_string: str) -> None:
        raise NotImplementedError

    @abstractmethod
    async def create_private_channel(
        self, *, session_string: str, title: str, about: str
    ) -> TelegramChannelInfo:
        raise NotImplementedError

    @abstractmethod
    async def inspect_channel(
        self, *, session_string: str, identifier: str
    ) -> TelegramChannelInfo:
        raise NotImplementedError

    @abstractmethod
    async def upload_file(
        self,
        *,
        session_string: str,
        tg_channel_id: int,
        tg_access_hash: int | None,
        file_path: Path,
        filename: str,
        caption: str = "",
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> TelegramUploadResult:
        raise NotImplementedError

    @abstractmethod
    async def download_message_media(
        self,
        *,
        session_string: str,
        tg_channel_id: int,
        tg_access_hash: int | None,
        tg_message_id: int,
        dest_path: Path,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> Path:
        raise NotImplementedError


def _extract_app_config(raw_config: Any) -> dict[str, int | str | float | bool]:
    result: dict[str, int | str | float | bool] = {}
    config_obj = getattr(raw_config, "config", None)
    entries = getattr(config_obj, "value", None)
    if not entries:
        return result
    for item in entries:
        key = getattr(item, "key", None)
        val_obj = getattr(item, "value", None)
        val = getattr(val_obj, "value", None)
        if isinstance(key, str) and isinstance(val, (int, str, float, bool)):
            result[key] = val
    return result


class TelethonClientAdapter(TelegramClientAdapter):
    """Real Telethon MTProto adapter using StringSession and server-side API credentials."""

    def __init__(self, api_id: int | None = None, api_hash: str | None = None) -> None:
        settings = get_settings()
        self.api_id = api_id if api_id is not None else settings.telegram_api_id
        self.api_hash = api_hash if api_hash is not None else settings.telegram_api_hash

    def _require_credentials(self) -> tuple[int, str]:
        if not self.api_id or not self.api_hash:
            raise TelegramNotConfiguredError(
                "Server-side TELEGRAM_API_ID and TELEGRAM_API_HASH are not configured."
            )
        return self.api_id, self.api_hash

    def _build_client(self, session_string: str = "") -> Any:
        from telethon import TelegramClient
        from telethon.sessions import StringSession

        api_id, api_hash = self._require_credentials()
        return TelegramClient(StringSession(session_string), api_id, api_hash)

    async def _build_account_info(self, client: Any) -> TelegramAccountInfo:
        from telethon.tl.functions.help import GetAppConfigRequest

        me = await client.get_me()
        is_premium = bool(getattr(me, "premium", False))
        app_config: dict[str, int | str | float | bool] = {}
        try:
            raw_cfg = await client(GetAppConfigRequest(hash=0))
            app_config = _extract_app_config(raw_cfg)
        except Exception:
            app_config = {}

        return TelegramAccountInfo(
            tg_user_id=int(me.id),
            username=getattr(me, "username", None),
            is_premium=is_premium,
            max_upload_bytes=compute_max_upload_bytes(is_premium=is_premium, app_config=app_config),
            session_string=client.session.save(),
        )

    async def send_code(self, phone: str) -> TelegramSendCodeResult:
        from telethon.errors import FloodWaitError

        client = self._build_client("")
        await client.connect()
        try:
            sent = await client.send_code_request(phone)
            return TelegramSendCodeResult(
                phone_code_hash=sent.phone_code_hash,
                session_string=client.session.save(),
            )
        except FloodWaitError as exc:
            raise TelegramFloodWaitError(int(exc.seconds)) from exc
        except Exception as exc:
            raise TelegramServiceError("Could not send Telegram login code.") from exc
        finally:
            await client.disconnect()

    async def sign_in_with_code(
        self, *, session_string: str, phone: str, code: str, phone_code_hash: str
    ) -> TelegramAccountInfo:
        from telethon.errors import (
            FloodWaitError,
            PhoneCodeExpiredError,
            PhoneCodeInvalidError,
            SessionPasswordNeededError,
        )

        client = self._build_client(session_string)
        await client.connect()
        try:
            await client.sign_in(phone=phone, code=code, phone_code_hash=phone_code_hash)
            return await self._build_account_info(client)
        except SessionPasswordNeededError as exc:
            raise TelegramPasswordNeededError("Two-factor authentication password is required.") from exc
        except PhoneCodeInvalidError as exc:
            raise TelegramInvalidCodeError("Invalid Telegram login code.") from exc
        except PhoneCodeExpiredError as exc:
            raise TelegramCodeExpiredError("Telegram login code expired. Please request a new code.") from exc
        except FloodWaitError as exc:
            raise TelegramFloodWaitError(int(exc.seconds)) from exc
        except Exception as exc:
            raise TelegramServiceError("Telegram code verification failed.") from exc
        finally:
            await client.disconnect()

    async def sign_in_with_password(
        self, *, session_string: str, password: str
    ) -> TelegramAccountInfo:
        from telethon.errors import FloodWaitError, PasswordHashInvalidError

        client = self._build_client(session_string)
        await client.connect()
        try:
            await client.sign_in(password=password)
            return await self._build_account_info(client)
        except PasswordHashInvalidError as exc:
            raise TelegramInvalidPasswordError("Invalid Telegram 2FA password.") from exc
        except FloodWaitError as exc:
            raise TelegramFloodWaitError(int(exc.seconds)) from exc
        except Exception as exc:
            raise TelegramServiceError("Telegram 2FA verification failed.") from exc
        finally:
            await client.disconnect()

    async def inspect_account(self, *, session_string: str) -> TelegramAccountInfo:
        from telethon.errors import FloodWaitError

        client = self._build_client(session_string)
        await client.connect()
        try:
            if not await client.is_user_authorized():
                raise TelegramServiceError("Telegram session is no longer authorized.")
            return await self._build_account_info(client)
        except FloodWaitError as exc:
            raise TelegramFloodWaitError(int(exc.seconds)) from exc
        finally:
            await client.disconnect()

    async def log_out(self, *, session_string: str) -> None:
        client = self._build_client(session_string)
        await client.connect()
        try:
            if await client.is_user_authorized():
                await client.log_out()
        finally:
            await client.disconnect()

    async def create_private_channel(
        self, *, session_string: str, title: str, about: str
    ) -> TelegramChannelInfo:
        from telethon.errors import FloodWaitError
        from telethon.tl.functions.channels import CreateChannelRequest

        client = self._build_client(session_string)
        await client.connect()
        try:
            result = await client(
                CreateChannelRequest(
                    title=title,
                    about=about,
                    broadcast=True,
                    megagroup=False,
                )
            )
            channel = result.chats[0]
            return TelegramChannelInfo(
                tg_channel_id=int(channel.id),
                tg_access_hash=int(getattr(channel, "access_hash", 0)) or None,
                title=str(getattr(channel, "title", title)),
                is_private=not bool(getattr(channel, "username", None)),
                can_post=True,
                can_read=True,
            )
        except FloodWaitError as exc:
            raise TelegramFloodWaitError(int(exc.seconds)) from exc
        except Exception as exc:
            raise TelegramServiceError("Could not create private Telegram channel.") from exc
        finally:
            await client.disconnect()

    async def inspect_channel(
        self, *, session_string: str, identifier: str
    ) -> TelegramChannelInfo:
        from telethon.errors import FloodWaitError
        from telethon.tl.types import Channel

        raw = identifier.strip()
        target: int | str = int(raw) if raw.lstrip("-").isdigit() else raw

        client = self._build_client(session_string)
        await client.connect()
        try:
            entity = await client.get_entity(target)
            if not isinstance(entity, Channel):
                raise TelegramServiceError("Target must be a Telegram channel.")
            is_private = not bool(getattr(entity, "username", None))
            is_creator = bool(getattr(entity, "creator", False))
            admin_rights = getattr(entity, "admin_rights", None)
            can_post = is_creator or bool(getattr(admin_rights, "post_messages", False))
            return TelegramChannelInfo(
                tg_channel_id=int(entity.id),
                tg_access_hash=int(getattr(entity, "access_hash", 0)) or None,
                title=str(getattr(entity, "title", "Unnamed Channel")),
                is_private=is_private,
                can_post=can_post,
                can_read=True,
            )
        except TelegramServiceError:
            raise
        except FloodWaitError as exc:
            raise TelegramFloodWaitError(int(exc.seconds)) from exc
        except Exception as exc:
            raise TelegramServiceError("Could not access or verify the specified channel.") from exc
        finally:
            await client.disconnect()

    async def upload_file(
        self,
        *,
        session_string: str,
        tg_channel_id: int,
        tg_access_hash: int | None,
        file_path: Path,
        filename: str,
        caption: str = "",
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> TelegramUploadResult:
        from telethon.errors import FloodWaitError
        from telethon.tl.types import InputPeerChannel

        client = self._build_client(session_string)
        await client.connect()
        try:
            target: Any
            if tg_access_hash is not None:
                target = InputPeerChannel(channel_id=tg_channel_id, access_hash=tg_access_hash)
            else:
                target = await client.get_entity(tg_channel_id)

            message = await client.send_file(
                target,
                file=str(file_path),
                caption=caption or filename,
                force_document=True,
                progress_callback=progress_callback,
            )
            doc = getattr(message, "document", None)
            doc_id = int(getattr(doc, "id", 0)) or None
            return TelegramUploadResult(
                tg_message_id=int(message.id),
                tg_document_id=doc_id,
                size_bytes=file_path.stat().st_size,
            )
        except FloodWaitError as exc:
            raise TelegramFloodWaitError(int(exc.seconds)) from exc
        except Exception as exc:
            raise TelegramServiceError("Failed to upload file to Telegram.") from exc
        finally:
            await client.disconnect()

    async def download_message_media(
        self,
        *,
        session_string: str,
        tg_channel_id: int,
        tg_access_hash: int | None,
        tg_message_id: int,
        dest_path: Path,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> Path:
        from telethon.errors import FloodWaitError
        from telethon.tl.types import InputPeerChannel

        dest_path.parent.mkdir(parents=True, exist_ok=True)
        client = self._build_client(session_string)
        await client.connect()
        try:
            target: Any
            if tg_access_hash is not None:
                target = InputPeerChannel(channel_id=tg_channel_id, access_hash=tg_access_hash)
            else:
                target = await client.get_entity(tg_channel_id)

            msg = await client.get_messages(target, ids=tg_message_id)
            if msg is None or not getattr(msg, "media", None):
                raise TelegramServiceError(f"Telegram message {tg_message_id} or its media was not found.")
            saved = await client.download_media(
                msg,
                file=str(dest_path),
                progress_callback=progress_callback,
            )
            if not saved or not Path(saved).is_file():
                raise TelegramServiceError(f"Failed to download media for message {tg_message_id}.")
            return Path(saved)
        except TelegramServiceError:
            raise
        except FloodWaitError as exc:
            raise TelegramFloodWaitError(int(exc.seconds)) from exc
        except Exception as exc:
            raise TelegramServiceError("Failed to download file from Telegram.") from exc
        finally:
            await client.disconnect()
