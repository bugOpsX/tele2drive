import base64
import hashlib
import os
import uuid
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.telegram import get_telegram_manager
from app.core.config import Settings
from app.models.settings import OwnerSettings
from app.models.storage import FileChunk, StoredFile
from app.models.telegram import TelegramAccount
from app.services.file_processing import reconstruct_file
from app.services.manifest import parse_and_validate_manifest
from app.services.staging import LocalStagingBackend, get_staging_backend
from app.services.telegram.client import TelegramUploadResult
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


class FailOnceMockAdapter(MockTelegramClientAdapter):
    def __init__(self, fail_on_call: int, **kwargs: object) -> None:
        super().__init__(**kwargs)  # type: ignore[arg-type]
        self.fail_on_call = fail_on_call
        self.upload_calls = 0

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
        self.upload_calls += 1
        if self.upload_calls == self.fail_on_call:
            raise RuntimeError("Simulated transient Telegram upload failure")
        return await super().upload_file(
            session_string=session_string,
            tg_channel_id=tg_channel_id,
            tg_access_hash=tg_access_hash,
            file_path=file_path,
            filename=filename,
            caption=caption,
            progress_callback=progress_callback,
        )


def test_oversized_chunked_upload_manifest_and_retry_resume(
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
    # Fail on 2nd upload call (chunk index 1) to prove retry resumes from chunk 0
    adapter = FailOnceMockAdapter(fail_on_call=2, valid_code="12345")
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
            patch("app.api.v1.uploads.enqueue_upload_task", return_value="mock-task-chunked"),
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

            # Simulate a 200 KiB Telegram account limit and 128 KiB chunk size for testing
            tg_acc = db_session.scalar(select(TelegramAccount).where(TelegramAccount.owner_id == owner_id))
            assert tg_acc is not None
            tg_acc.max_upload_bytes = 200 * 1024
            owner_cfg = db_session.get(OwnerSettings, owner_id)
            assert owner_cfg is not None
            owner_cfg.preferred_chunk_bytes = 128 * 1024
            db_session.commit()

            # Create 300 KiB payload -> exceeds 200 KiB limit -> splits into 3 chunks (128 + 128 + 44 KiB)
            payload = os.urandom(300 * 1024)
            expected_sha = hashlib.sha256(payload).hexdigest()

            init_res = auth_client.post(
                "/api/v1/uploads/init",
                json={"filename": "large-movie.mkv", "total_size_bytes": len(payload)},
                headers={"X-CSRF-Token": csrf},
            )
            upload_id = init_res.json()["id"]
            auth_client.put(
                f"/api/v1/uploads/{upload_id}/parts/0",
                content=payload,
                headers={"X-CSRF-Token": csrf},
            )
            comp = auth_client.post(f"/api/v1/uploads/{upload_id}/complete", headers={"X-CSRF-Token": csrf})
            job_id = uuid.UUID(comp.json()["job"]["id"])

            # Attempt 1: uploads chunk 0, fails on chunk 1
            j1 = process_upload_job_sync(db_session, job_id=job_id, staging=staging, adapter=adapter)
            assert j1.status == "failed"
            assert adapter.upload_calls == 2

            # Attempt 2 (retry): skips chunk 0, uploads chunk 1, chunk 2, AND manifest v1!
            j2 = process_upload_job_sync(db_session, job_id=job_id, staging=staging, adapter=adapter)
            assert j2.status == "completed"
            assert adapter.upload_calls == 5  # 2 from attempt 1 + 3 (chunk1, chunk2, manifest) = 5

            stored = db_session.get(StoredFile, j2.file_id)
            assert stored is not None
            assert stored.is_chunked is True
            assert stored.chunk_count == 3
            assert stored.manifest_tg_message_id is not None
            assert stored.manifest_version == 1

            # Verify DB chunk rows
            chunks = db_session.scalars(
                select(FileChunk).where(FileChunk.file_id == stored.id).order_by(FileChunk.chunk_index)
            ).all()
            assert len(chunks) == 3
            assert all(c.status == "uploaded" and c.tg_message_id is not None for c in chunks)

            # Parse uploaded manifest from mock Telegram and reconstruct original binary!
            raw_manifest = adapter.uploaded_files[stored.manifest_tg_message_id]
            manifest = parse_and_validate_manifest(raw_manifest)
            assert manifest.original_sha256 == expected_sha
            assert manifest.chunk_count == 3

            rec_dir = tmp_path / "rec"
            rec_dir.mkdir()
            chunk_paths = []
            for mc in manifest.chunks:
                cp = rec_dir / f"c{mc.index}"
                cp.write_bytes(adapter.uploaded_files[mc.tg_message_id])
                chunk_paths.append(cp)

            out_file = rec_dir / "reconstructed.mkv"
            rec_size, rec_sha = reconstruct_file(
                chunk_paths,
                out_file,
                expected_chunk_sha256s=[mc.sha256 for mc in manifest.chunks],
                expected_total_sha256=manifest.original_sha256,
                expected_total_size=manifest.original_size_bytes,
            )
            assert rec_size == len(payload)
            assert rec_sha == expected_sha
            assert out_file.read_bytes() == payload
    finally:
        app.dependency_overrides.pop(get_telegram_manager, None)  # type: ignore[union-attr]
        app.dependency_overrides.pop(get_staging_backend, None)  # type: ignore[union-attr]
