from app.services.telegram.client import (
    TelegramAccountInfo,
    TelegramClientAdapter,
    TelegramCodeExpiredError,
    TelegramInvalidCodeError,
    TelegramInvalidPasswordError,
    TelegramPasswordNeededError,
    TelegramSendCodeResult,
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
