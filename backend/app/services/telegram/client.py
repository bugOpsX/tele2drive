from abc import ABC, abstractmethod
from dataclasses import dataclass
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
