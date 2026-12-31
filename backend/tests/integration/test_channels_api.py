import base64
import os
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.api.v1.telegram import get_telegram_manager
from app.core.config import Settings
from app.services.telegram.client import TelegramChannelInfo
from app.services.telegram.login_state import PendingTelegramLogin, TelegramLoginStateStore
from app.services.telegram.manager import TelegramConnectionManager
from app.services.telegram.mock_client import MockTelegramClientAdapter


class InMemoryStateStore(TelegramLoginStateStore):
    def __init__(self) -> None:
        self._data: dict[uuid.UUID, PendingTelegramLogin] = {}

    def save(self, owner_id: uuid.UUID, state: PendingTelegramLogin) -> None:
        self._data[owner_id] = state

    def get(self, owner_id: uuid.UUID) -> PendingTelegramLogin | None:
        return self._data.get(owner_id)

    def clear(self, owner_id: uuid.UUID) -> None:
        self._data.pop(owner_id, None)


def _setup_and_connect_telegram(client: TestClient) -> str:
    reg = client.post(
        "/api/v1/auth/setup",
        json={"email": "owner@example.com", "password": "StrongPassword!123"},
    )
    assert reg.status_code == 201
    csrf = str(reg.json()["csrf_token"])
    client.post(
        "/api/v1/telegram/auth/start",
        json={"phone": "+15551234567"},
        headers={"X-CSRF-Token": csrf},
    )
    res = client.post(
        "/api/v1/telegram/auth/verify-code",
        json={"code": "12345"},
        headers={"X-CSRF-Token": csrf},
    )
    assert res.status_code == 200
    return csrf


def test_private_channel_lifecycle_and_validation(auth_client: TestClient) -> None:
    enc_key = base64.b64encode(os.urandom(32)).decode("ascii")
    settings = Settings(
        telegram_api_id=123456,
        telegram_api_hash="mock-api-hash",
        session_encryption_key=enc_key,
    )
    adapter = MockTelegramClientAdapter(valid_code="12345")
    # Seed a public channel and a read-only private channel
    adapter.channels["public-1"] = TelegramChannelInfo(
        tg_channel_id=777001,
        tg_access_hash=11,
        title="Public Channel",
        is_private=False,
        can_post=True,
        can_read=True,
    )
    adapter.channels["readonly-1"] = TelegramChannelInfo(
        tg_channel_id=777002,
        tg_access_hash=22,
        title="Read Only Private",
        is_private=True,
        can_post=False,
        can_read=True,
    )
    adapter.channels["valid-priv-1"] = TelegramChannelInfo(
        tg_channel_id=777003,
        tg_access_hash=33,
        title="My Existing Private Vault",
        is_private=True,
        can_post=True,
        can_read=True,
    )
    manager = TelegramConnectionManager(adapter=adapter, state_store=InMemoryStateStore())
    app = auth_client.app
    app.dependency_overrides[get_telegram_manager] = lambda: manager  # type: ignore[union-attr]

    try:
        with (
            patch("app.services.telegram.manager.get_settings", return_value=settings),
            patch("app.services.channels.get_settings", return_value=settings),
            patch("app.api.v1.telegram.check_rate_limit", return_value=None),
        ):
            csrf = _setup_and_connect_telegram(auth_client)

            # CSRF enforced
            assert auth_client.post("/api/v1/channels/create", json={"title": "Vault"}).status_code == 403

            # Reject public channel & read-only channel
            pub = auth_client.post(
                "/api/v1/channels/connect",
                json={"identifier": "public-1"},
                headers={"X-CSRF-Token": csrf},
            )
            assert pub.status_code == 403

            ro = auth_client.post(
                "/api/v1/channels/connect",
                json={"identifier": "readonly-1"},
                headers={"X-CSRF-Token": csrf},
            )
            assert ro.status_code == 403

            # Create first private channel -> auto-default
            ch1 = auth_client.post(
                "/api/v1/channels/create",
                json={"title": "Primary Vault"},
                headers={"X-CSRF-Token": csrf},
            )
            assert ch1.status_code == 201
            ch1_id = ch1.json()["id"]
            assert ch1.json()["is_private"] is True
            assert ch1.json()["is_active_default"] is True

            # Connect second valid existing private channel -> not default
            ch2 = auth_client.post(
                "/api/v1/channels/connect",
                json={"identifier": "valid-priv-1"},
                headers={"X-CSRF-Token": csrf},
            )
            assert ch2.status_code == 200
            ch2_id = ch2.json()["id"]
            assert ch2.json()["is_active_default"] is False

            # Set second channel as default
            sd = auth_client.post(
                f"/api/v1/channels/{ch2_id}/set-default",
                headers={"X-CSRF-Token": csrf},
            )
            assert sd.status_code == 200
            assert sd.json()["is_active_default"] is True

            # Verify first channel still works
            ver = auth_client.post(
                f"/api/v1/channels/{ch1_id}/verify",
                headers={"X-CSRF-Token": csrf},
            )
            assert ver.status_code == 200
            assert ver.json()["permission_status"] == "verified"

            # Detach first channel
            det = auth_client.delete(
                f"/api/v1/channels/{ch1_id}",
                headers={"X-CSRF-Token": csrf},
            )
            assert det.status_code == 200

            remaining = auth_client.get("/api/v1/channels").json()
            assert len(remaining) == 1
            assert remaining[0]["id"] == ch2_id
    finally:
        app.dependency_overrides.pop(get_telegram_manager, None)  # type: ignore[union-attr]
