import base64
import hashlib
import os
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.telegram import get_telegram_manager
from app.core.config import Settings
from app.models.settings import OwnerSettings
from app.models.telegram import TelegramAccount
from app.services.staging import LocalStagingBackend, get_staging_backend
from app.services.telegram.login_state import PendingTelegramLogin, TelegramLoginStateStore
from app.services.telegram.manager import TelegramConnectionManager
from app.services.telegram.mock_client import MockTelegramClientAdapter
from app.workers.download import process_download_job_sync
from app.workers.upload import process_upload_job_sync


class InMemoryStateStore(TelegramLoginStateStore):
    def __init__(self) -> None:
        self._data: dict[uuid.UUID, PendingTelegramLogin] = {}

    def save(self, owner_id: uuid.UUID, state: PendingTelegramLogin) -> None:
        self._data[owner_id] = state

    def get(self, owner_id: uuid.UUID) -> PendingTelegramLogin | None:
        return self._data.get(owner_id)

    def clear(self, owner_id: uuid.UUID) -> None:
        self._data.pop(owner_id, None)


def test_folders_files_dashboard_and_chunked_download_stream(
    auth_client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    enc_key = base64.b64encode(os.urandom(32)).decode("ascii")
    settings = Settings(
        telegram_api_id=123456,
        telegram_api_hash="mock-api-hash",
        session_encryption_key=enc_key,
        staging_min_free_bytes=0,
        upload_part_size_bytes=512 * 1024,
    )
    staging = LocalStagingBackend(tmp_path)
    adapter = MockTelegramClientAdapter(valid_code="12345")
    manager = TelegramConnectionManager(adapter=adapter, state_store=InMemoryStateStore())
    app = auth_client.app
    app.dependency_overrides[get_telegram_manager] = lambda: manager  # type: ignore[union-attr]
    app.dependency_overrides[get_staging_backend] = lambda: staging  # type: ignore[union-attr]

    try:
        with (
            patch("app.services.telegram.manager.get_settings", return_value=settings),
            patch("app.services.channels.get_settings", return_value=settings),
            patch("app.services.uploads.get_settings", return_value=settings),
            patch("app.workers.upload.get_settings", return_value=settings),
            patch("app.workers.download.get_settings", return_value=settings),
            patch("app.api.v1.telegram.check_rate_limit", return_value=None),
            patch("app.api.v1.uploads.enqueue_upload_task", return_value="mock-up"),
            patch("app.api.v1.files.enqueue_download_task", return_value="mock-dl"),
        ):
            reg = auth_client.post(
                "/api/v1/auth/setup",
                json={"email": "owner@example.com", "password": "StrongPassword!123"},
            )
            csrf = str(reg.json()["csrf_token"])
            owner_id = uuid.UUID(reg.json()["user"]["id"])
            auth_client.post("/api/v1/telegram/auth/start", json={"phone": "+15551234567"}, headers={"X-CSRF-Token": csrf})
            auth_client.post("/api/v1/telegram/auth/verify-code", json={"code": "12345"}, headers={"X-CSRF-Token": csrf})
            auth_client.post("/api/v1/channels/create", json={"title": "Vault"}, headers={"X-CSRF-Token": csrf})

            # Create folder
            f_res = auth_client.post("/api/v1/folders", json={"name": "Videos"}, headers={"X-CSRF-Token": csrf})
            assert f_res.status_code == 201
            folder_id = f_res.json()["id"]

            # Force chunking via small account limit
            tg = db_session.scalar(select(TelegramAccount).where(TelegramAccount.owner_id == owner_id))
            assert tg is not None
            tg.max_upload_bytes = 150 * 1024
            cfg = db_session.get(OwnerSettings, owner_id)
            assert cfg is not None
            cfg.preferred_chunk_bytes = 100 * 1024
            db_session.commit()

            payload = os.urandom(240 * 1024)
            expected_sha = hashlib.sha256(payload).hexdigest()

            init_res = auth_client.post(
                "/api/v1/uploads/init",
                json={"filename": "clip.mp4", "total_size_bytes": len(payload), "folder_id": folder_id},
                headers={"X-CSRF-Token": csrf},
            )
            upload_id = init_res.json()["id"]
            auth_client.put(f"/api/v1/uploads/{upload_id}/parts/0", content=payload, headers={"X-CSRF-Token": csrf})
            comp = auth_client.post(f"/api/v1/uploads/{upload_id}/complete", headers={"X-CSRF-Token": csrf})
            up_job_id = uuid.UUID(comp.json()["job"]["id"])
            up_job = process_upload_job_sync(db_session, job_id=up_job_id, staging=staging, adapter=adapter)
            assert up_job.status == "completed"
            file_id = str(up_job.file_id)

            # Search & dashboard summary
            found = auth_client.get(f"/api/v1/files?q=clip&folder_id={folder_id}").json()
            assert len(found) == 1
            assert found[0]["is_chunked"] is True

            summary = auth_client.get("/api/v1/dashboard/summary").json()
            assert summary["total_indexed_files"] == 1
            assert summary["total_indexed_bytes"] == len(payload)
            assert summary["chunked_files_count"] == 1

            # Request download -> run download worker -> stream back & verify exact SHA-256!
            dl_req = auth_client.post(f"/api/v1/files/{file_id}/download", headers={"X-CSRF-Token": csrf})
            assert dl_req.status_code == 202
            dl_job_id = dl_req.json()["id"]
            dl_job = process_download_job_sync(
                db_session, job_id=uuid.UUID(dl_job_id), staging=staging, adapter=adapter
            )
            assert dl_job.status == "completed"

            stream_res = auth_client.get(f"/api/v1/files/{file_id}/download/{dl_job_id}/stream")
            assert stream_res.status_code == 200
            assert hashlib.sha256(stream_res.content).hexdigest() == expected_sha
            assert stream_res.content == payload
            assert "clip.mp4" in stream_res.headers.get("content-disposition", "")

            # Cleanup after delivery
            assert not (tmp_path / f"downloads/{dl_job_id}").exists()
    finally:
        app.dependency_overrides.pop(get_telegram_manager, None)  # type: ignore[union-attr]
        app.dependency_overrides.pop(get_staging_backend, None)  # type: ignore[union-attr]
