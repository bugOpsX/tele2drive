from collections.abc import Callable
from pathlib import Path

from app.services.telegram.client import (
    TelegramAccountInfo,
    TelegramChannelInfo,
    TelegramClientAdapter,
    TelegramCodeExpiredError,
    TelegramInvalidCodeError,
    TelegramInvalidPasswordError,
    TelegramPasswordNeededError,
    TelegramSendCodeResult,
    TelegramServiceError,
    TelegramUploadResult,
)
from app.services.telegram.limits import compute_max_upload_bytes


class MockTelegramClientAdapter(TelegramClientAdapter):
    """Deterministic in-memory mock adapter for automated tests (no real Telegram network calls)."""

    def __init__(
        self,
        *,
        valid_code: str = "12345",
        expired_code: str = "00000",
        require_2fa: bool = False,
        valid_2fa_password: str = "tg-2fa-secret",
        is_premium: bool = False,
        tg_user_id: int = 999000111,
        username: str | None = "mock_owner",
    ) -> None:
        self.valid_code = valid_code
        self.expired_code = expired_code
        self.require_2fa = require_2fa
        self.valid_2fa_password = valid_2fa_password
        self.is_premium = is_premium
        self.tg_user_id = tg_user_id
        self.username = username
        self.logged_out_sessions: list[str] = []
        self._next_channel_id = 1002003000
        self.channels: dict[str, TelegramChannelInfo] = {}
        self._next_message_id = 500
        self.uploaded_files: dict[int, bytes] = {}

    def _info(self, session_string: str) -> TelegramAccountInfo:
        return TelegramAccountInfo(
            tg_user_id=self.tg_user_id,
            username=self.username,
            is_premium=self.is_premium,
            max_upload_bytes=compute_max_upload_bytes(is_premium=self.is_premium),
            session_string=session_string,
        )

    async def send_code(self, phone: str) -> TelegramSendCodeResult:
        return TelegramSendCodeResult(
            phone_code_hash=f"mock-hash-{phone}",
            session_string=f"mock-session-pending-{phone}",
        )

    async def sign_in_with_code(
        self, *, session_string: str, phone: str, code: str, phone_code_hash: str
    ) -> TelegramAccountInfo:
        if code == self.expired_code:
            raise TelegramCodeExpiredError("Telegram login code expired. Please request a new code.")
        if code != self.valid_code:
            raise TelegramInvalidCodeError("Invalid Telegram login code.")
        if self.require_2fa:
            raise TelegramPasswordNeededError("Two-factor authentication password is required.")
        return self._info(f"mock-auth-session-{phone}")

    async def sign_in_with_password(
        self, *, session_string: str, password: str
    ) -> TelegramAccountInfo:
        if password != self.valid_2fa_password:
            raise TelegramInvalidPasswordError("Invalid Telegram 2FA password.")
        return self._info(session_string.replace("pending", "auth-2fa"))

    async def inspect_account(self, *, session_string: str) -> TelegramAccountInfo:
        return self._info(session_string)

    async def log_out(self, *, session_string: str) -> None:
        self.logged_out_sessions.append(session_string)

    async def create_private_channel(
        self, *, session_string: str, title: str, about: str
    ) -> TelegramChannelInfo:
        self._next_channel_id += 1
        info = TelegramChannelInfo(
            tg_channel_id=self._next_channel_id,
            tg_access_hash=987654321,
            title=title,
            is_private=True,
            can_post=True,
            can_read=True,
        )
        self.channels[str(info.tg_channel_id)] = info
        return info

    async def inspect_channel(
        self, *, session_string: str, identifier: str
    ) -> TelegramChannelInfo:
        key = identifier.strip()
        if key in self.channels:
            return self.channels[key]
        raise TelegramServiceError("Mock channel not found.")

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
        data = file_path.read_bytes()
        self._next_message_id += 1
        msg_id = self._next_message_id
        self.uploaded_files[msg_id] = data
        if progress_callback:
            progress_callback(len(data), len(data))
        return TelegramUploadResult(
            tg_message_id=msg_id,
            tg_document_id=msg_id * 10,
            size_bytes=len(data),
        )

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
        if tg_message_id not in self.uploaded_files:
            raise TelegramServiceError(f"Mock message {tg_message_id} not found.")
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        data = self.uploaded_files[tg_message_id]
        dest_path.write_bytes(data)
        if progress_callback:
            progress_callback(len(data), len(data))
        return dest_path
