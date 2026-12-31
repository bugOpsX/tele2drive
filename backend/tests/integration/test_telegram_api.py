import base64
import os
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.api.v1.telegram import get_telegram_manager
from app.core.config import Settings
from app.services.telegram.login_state import PendingTelegramLogin, TelegramLoginStateStore
from app.services.telegram.manager import TelegramConnectionManager
from app.services.telegram.mock_client import MockTelegramClientAdapter


class InMemoryLoginStateStore(TelegramLoginStateStore):
    def __init__(self) -> None:
        self._data: dict[uuid.UUID, PendingTelegramLogin] = {}

    def save(self, owner_id: uuid.UUID, state: PendingTelegramLogin) -> None:
        self._data[owner_id] = state

    def get(self, owner_id: uuid.UUID) -> PendingTelegramLogin | None:
        return self._data.get(owner_id)

    def clear(self, owner_id: uuid.UUID) -> None:
        self._data.pop(owner_id, None)


def _setup_owner(client: TestClient) -> str:
    res = client.post(
        "/api/v1/auth/setup",
        json={"email": "owner@example.com", "password": "StrongPassword!123"},
    )
    assert res.status_code == 201
    return str(res.json()["csrf_token"])


def test_telegram_login_with_otp_and_disconnect(auth_client: TestClient) -> None:
    enc_key = base64.b64encode(os.urandom(32)).decode("ascii")
    settings = Settings(
        telegram_api_id=123456,
        telegram_api_hash="mock-api-hash-value",
        session_encryption_key=enc_key,
    )
    mock_adapter = MockTelegramClientAdapter(valid_code="54321", is_premium=False)
    state_store = InMemoryLoginStateStore()
    manager = TelegramConnectionManager(adapter=mock_adapter, state_store=state_store)

    app = auth_client.app
    app.dependency_overrides[get_telegram_manager] = lambda: manager  # type: ignore[union-attr]

    try:
        with (
            patch("app.services.telegram.manager.get_settings", return_value=settings),
            patch("app.api.v1.telegram.check_rate_limit", return_value=None),
        ):
            csrf = _setup_owner(auth_client)

            # Initially disconnected
            st = auth_client.get("/api/v1/telegram/status")
            assert st.status_code == 200
            assert st.json()["connected"] is False
            assert st.json()["configured"] is True

            # CSRF enforced
            assert auth_client.post("/api/v1/telegram/auth/start", json={"phone": "+15551234567"}).status_code == 403

            # Start login
            start = auth_client.post(
                "/api/v1/telegram/auth/start",
                json={"phone": "+15551234567"},
                headers={"X-CSRF-Token": csrf},
            )
            assert start.status_code == 200
            assert start.json()["status"] == "awaiting_code"

            # Expired & invalid codes rejected
            assert (
                auth_client.post(
                    "/api/v1/telegram/auth/verify-code",
                    json={"code": "00000"},
                    headers={"X-CSRF-Token": csrf},
                ).status_code
                == 400
            )
            assert (
                auth_client.post(
                    "/api/v1/telegram/auth/verify-code",
                    json={"code": "99999"},
                    headers={"X-CSRF-Token": csrf},
                ).status_code
                == 400
            )

            # Valid code connects and never exposes session/api_hash
            ok = auth_client.post(
                "/api/v1/telegram/auth/verify-code",
                json={"code": "54321"},
                headers={"X-CSRF-Token": csrf},
            )
            assert ok.status_code == 200
            body_text = ok.text
            assert "mock-api-hash-value" not in body_text
            assert "encrypted_session" not in body_text
            assert "mock-auth-session" not in body_text
            assert ok.json()["status"] == "connected"
            assert ok.json()["account"]["phone_masked"] == "+15*******67"

            # Refresh limits reflects upgraded premium status
            mock_adapter.is_premium = True
            ref = auth_client.post("/api/v1/telegram/refresh-limits", headers={"X-CSRF-Token": csrf})
            assert ref.status_code == 200
            assert ref.json()["is_premium"] is True
            assert ref.json()["max_upload_bytes"] > 3 * 1024 * 1024 * 1024

            # Disconnect calls remote log_out and clears DB row
            disc = auth_client.post("/api/v1/telegram/disconnect", headers={"X-CSRF-Token": csrf})
            assert disc.status_code == 200
            assert len(mock_adapter.logged_out_sessions) == 1
            st_after = auth_client.get("/api/v1/telegram/status")
            assert st_after.json()["connected"] is False
    finally:
        app.dependency_overrides.pop(get_telegram_manager, None)  # type: ignore[union-attr]


def test_telegram_login_with_2fa(auth_client: TestClient) -> None:
    enc_key = base64.b64encode(os.urandom(32)).decode("ascii")
    settings = Settings(
        telegram_api_id=123456,
        telegram_api_hash="mock-api-hash-value",
        session_encryption_key=enc_key,
    )
    mock_adapter = MockTelegramClientAdapter(
        valid_code="11111", require_2fa=True, valid_2fa_password="correct-2fa-password"
    )
    manager = TelegramConnectionManager(adapter=mock_adapter, state_store=InMemoryLoginStateStore())

    app = auth_client.app
    app.dependency_overrides[get_telegram_manager] = lambda: manager  # type: ignore[union-attr]

    try:
        with (
            patch("app.services.telegram.manager.get_settings", return_value=settings),
            patch("app.api.v1.telegram.check_rate_limit", return_value=None),
        ):
            csrf = _setup_owner(auth_client)
            auth_client.post(
                "/api/v1/telegram/auth/start",
                json={"phone": "+15559876543"},
                headers={"X-CSRF-Token": csrf},
            )
            step2 = auth_client.post(
                "/api/v1/telegram/auth/verify-code",
                json={"code": "11111"},
                headers={"X-CSRF-Token": csrf},
            )
            assert step2.status_code == 200
            assert step2.json()["status"] == "awaiting_2fa"

            # Wrong 2FA password fails
            bad = auth_client.post(
                "/api/v1/telegram/auth/verify-2fa",
                json={"password": "wrong-password"},
                headers={"X-CSRF-Token": csrf},
            )
            assert bad.status_code == 400

            # Correct 2FA password connects
            ok = auth_client.post(
                "/api/v1/telegram/auth/verify-2fa",
                json={"password": "correct-2fa-password"},
                headers={"X-CSRF-Token": csrf},
            )
            assert ok.status_code == 200
            assert ok.json()["status"] == "connected"
    finally:
        app.dependency_overrides.pop(get_telegram_manager, None)  # type: ignore[union-attr]
