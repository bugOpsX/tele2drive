import uuid
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.core.security import utcnow
from app.models.channel import StorageChannel
from app.models.storage import Job, UploadSession
from app.models.telegram import TelegramAccount
from app.models.user import User
from app.services.events import job_events_channel, publish_job_event
from app.services.staging import LocalStagingBackend
from app.workers.maintenance import cleanup_expired_staging_sync


def test_websocket_rejects_unauthenticated(auth_client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect):
        with auth_client.websocket_connect("/api/v1/ws/jobs"):
            pass


def test_publish_job_event_formats_and_publishes() -> None:
    owner_id = uuid.uuid4()
    job_id = uuid.uuid4()
    with patch("app.services.events.get_redis_client") as mock_redis:
        publish_job_event(
            owner_id,
            job_id=job_id,
            job_type="upload",
            status="completed",
            bytes_processed=1024,
            bytes_total=1024,
        )
        mock_redis.return_value.publish.assert_called_once()
        channel, payload = mock_redis.return_value.publish.call_args.args
        assert channel == job_events_channel(owner_id)
        assert '"status": "completed"' in payload


def test_cleanup_expired_staging_reaps_only_stale_items(
    db_session: Session, tmp_path: Path
) -> None:
    user = User(email="owner@example.com", password_hash="hash")
    db_session.add(user)
    db_session.flush()
    tg = TelegramAccount(
        owner_id=user.id,
        phone_masked="+15***67",
        encrypted_session="v1:mock",
        max_upload_bytes=1024 * 1024,
    )
    db_session.add(tg)
    db_session.flush()
    ch = StorageChannel(
        owner_id=user.id,
        telegram_account_id=tg.id,
        tg_channel_id=123456,
        title="Vault",
    )
    db_session.add(ch)
    db_session.flush()

    staging = LocalStagingBackend(tmp_path)

    # Expired open upload session (should be reaped)
    old_up = UploadSession(
        owner_id=user.id,
        storage_channel_id=ch.id,
        filename="old.bin",
        total_size_bytes=10,
        part_size_bytes=10,
        total_parts=1,
        received_parts=[],
        staging_key="uploads/old",
        status="open",
        expires_at=utcnow() - timedelta(hours=2),
    )
    # Active open upload session (must be preserved)
    active_up = UploadSession(
        owner_id=user.id,
        storage_channel_id=ch.id,
        filename="active.bin",
        total_size_bytes=10,
        part_size_bytes=10,
        total_parts=1,
        received_parts=[],
        staging_key="uploads/active",
        status="open",
        expires_at=utcnow() + timedelta(hours=2),
    )
    db_session.add_all([old_up, active_up])
    staging.write_bytes("uploads/old/parts/0", b"stale")
    staging.write_bytes("uploads/active/parts/0", b"keep")

    # Old completed download job (should be reaped)
    old_dl = Job(
        owner_id=user.id,
        job_type="download",
        status="completed",
        download_staging_key="downloads/placeholder/output",
        completed_at=utcnow() - timedelta(hours=3),
    )
    db_session.add(old_dl)
    db_session.commit()
    old_dl.download_staging_key = f"downloads/{old_dl.id}/output"
    staging.write_bytes(old_dl.download_staging_key, b"old-download")
    db_session.commit()

    result = cleanup_expired_staging_sync(db_session, staging=staging, retention_minutes=60)
    assert result["expired_uploads"] == 1
    assert result["reaped_downloads"] == 1
    assert old_up.status == "expired"
    assert active_up.status == "open"
    assert not staging.exists("uploads/old/parts/0")
    assert staging.exists("uploads/active/parts/0")
    assert not staging.exists(f"downloads/{old_dl.id}/output")
    assert old_dl.download_staging_key is None
