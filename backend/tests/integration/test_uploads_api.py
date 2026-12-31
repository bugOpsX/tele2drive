import base64
import hashlib
import os
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1.telegram import get_telegram_manager
from app.core.config import Settings
from app.models.storage import StoredFile
from app.services.staging import LocalStagingBackend, get_staging_backend
from app.services.telegram.login_state import PendingTelegramLogin, TelegramLoginStateStore
from app.services.telegram.manager import TelegramConnectionManager
from app.services.telegram.mock_client import MockTelegramClientAdapter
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


def test_resumable_upload_to_worker_lifecycle(
    auth_client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    enc_key = base64.b64encode(os.urandom(32)).decode("ascii")
    settings = Settings(
        telegram_api_id=123456,
        telegram_api_hash="mock-api-hash",
        session_encryption_key=enc_key,
        staging_min_free_bytes=0,
        upload_part_size_bytes=256 * 1024,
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
            patch("app.api.v1.telegram.check_rate_limit", return_value=None),
            patch("app.api.v1.uploads.enqueue_upload_task", return_value="mock-celery-task-1"),
        ):
            # Setup owner, connect Telegram, create default private channel
            reg = auth_client.post(
                "/api/v1/auth/setup",
                json={"email": "owner@example.com", "password": "StrongPassword!123"},
            )
            csrf = str(reg.json()["csrf_token"])
            auth_client.post("/api/v1/telegram/auth/start", json={"phone": "+15551234567"}, headers={"X-CSRF-Token": csrf})
            auth_client.post("/api/v1/telegram/auth/verify-code", json={"code": "12345"}, headers={"X-CSRF-Token": csrf})
            auth_client.post("/api/v1/channels/create", json={"title": "Vault"}, headers={"X-CSRF-Token": csrf})

            # Prepare 2-part payload (> 256 KiB)
            part0 = b"A" * (256 * 1024)
            part1 = b"B" * 1024
            full_payload = part0 + part1
            expected_sha = hashlib.sha256(full_payload).hexdigest()

            # Init upload with path-traversal filename -> sanitized
            init_res = auth_client.post(
                "/api/v1/uploads/init",
                json={"filename": "../../evil/report.bin", "total_size_bytes": len(full_payload)},
                headers={"X-CSRF-Token": csrf},
            )
            assert init_res.status_code == 201
            upload_id = init_res.json()["id"]
            assert init_res.json()["filename"] == "report.bin"
            assert init_res.json()["total_parts"] == 2

            # Upload part 0 only; complete must reject missing part 1
            p0 = auth_client.put(
                f"/api/v1/uploads/{upload_id}/parts/0",
                content=part0,
                headers={"X-CSRF-Token": csrf},
            )
            assert p0.status_code == 200
            assert auth_client.post(f"/api/v1/uploads/{upload_id}/complete", headers={"X-CSRF-Token": csrf}).status_code == 400

            # Upload part 1 and complete -> job is PENDING, NOT completed yet!
            p1 = auth_client.put(
                f"/api/v1/uploads/{upload_id}/parts/1",
                content=part1,
                headers={"X-CSRF-Token": csrf},
            )
            assert p1.status_code == 200
            comp = auth_client.post(f"/api/v1/uploads/{upload_id}/complete", headers={"X-CSRF-Token": csrf})
            assert comp.status_code == 202
            job_id = uuid.UUID(comp.json()["job"]["id"])
            assert comp.json()["job"]["status"] == "pending"

            # Execute worker synchronously using mock Telegram client
            finished_job = process_upload_job_sync(
                db_session, job_id=job_id, staging=staging, adapter=adapter
            )
            assert finished_job.status == "completed"
            assert finished_job.bytes_processed == len(full_payload)
            assert finished_job.file_id is not None

            stored = db_session.get(StoredFile, finished_job.file_id)
            assert stored is not None
            assert stored.sha256 == expected_sha
            assert stored.single_tg_message_id is not None
            assert stored.status == "completed"
            assert adapter.uploaded_files[stored.single_tg_message_id] == full_payload

            # Staging directory cleaned up
            assert not (tmp_path / f"uploads/{upload_id}").exists()

            # Job list reflects completed status
            jobs_res = auth_client.get("/api/v1/jobs?job_type=upload")
            assert jobs_res.status_code == 200
            assert jobs_res.json()[0]["status"] == "completed"
    finally:
        app.dependency_overrides.pop(get_telegram_manager, None)  # type: ignore[union-attr]
        app.dependency_overrides.pop(get_staging_backend, None)  # type: ignore[union-attr]
