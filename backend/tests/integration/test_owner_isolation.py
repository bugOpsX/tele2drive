import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.channel import StorageChannel
from app.models.storage import Folder, Job, StoredFile, UploadSession
from app.models.telegram import TelegramAccount
from app.models.user import User
from app.core.security import hash_password, utcnow
from datetime import timedelta


def test_cross_owner_isolation_blocks_access(auth_client: TestClient, db_session: Session) -> None:
    """Verify strict owner_id boundaries even when a second user exists in the database."""
    # Create User A (victim) directly in DB with owned resources
    victim = User(email="victim@example.com", password_hash=hash_password("VictimPassword!123"))
    db_session.add(victim)
    db_session.flush()

    tg_a = TelegramAccount(
        owner_id=victim.id,
        phone_masked="+10***01",
        encrypted_session="v1:victim-session",
        max_upload_bytes=1024 * 1024,
    )
    db_session.add(tg_a)
    db_session.flush()

    ch_a = StorageChannel(
        owner_id=victim.id,
        telegram_account_id=tg_a.id,
        tg_channel_id=900001,
        title="Victim Vault",
    )
    db_session.add(ch_a)
    db_session.flush()

    folder_a = Folder(owner_id=victim.id, name="PrivateDocs", normalized_path="/PrivateDocs")
    db_session.add(folder_a)
    db_session.flush()

    file_a = StoredFile(
        owner_id=victim.id,
        folder_id=folder_a.id,
        storage_channel_id=ch_a.id,
        original_filename="secret.pdf",
        size_bytes=512,
        status="completed",
        single_tg_message_id=123,
    )
    db_session.add(file_a)
    db_session.flush()

    up_a = UploadSession(
        owner_id=victim.id,
        storage_channel_id=ch_a.id,
        filename="pending.bin",
        total_size_bytes=100,
        part_size_bytes=100,
        total_parts=1,
        received_parts=[],
        staging_key=f"uploads/{uuid.uuid4()}",
        status="open",
        expires_at=utcnow() + timedelta(hours=1),
    )
    db_session.add(up_a)
    db_session.flush()

    job_a = Job(owner_id=victim.id, file_id=file_a.id, job_type="download", status="pending")
    db_session.add(job_a)
    db_session.commit()

    # Log in as User B (attacker)
    attacker = User(email="attacker@example.com", password_hash=hash_password("AttackerPass!123"))
    db_session.add(attacker)
    db_session.commit()

    login_res = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "attacker@example.com", "password": "AttackerPass!123"},
    )
    assert login_res.status_code == 200
    csrf = str(login_res.json()["csrf_token"])
    hdr = {"X-CSRF-Token": csrf}

    # Listings return empty for attacker
    assert auth_client.get("/api/v1/channels").json() == []
    assert auth_client.get("/api/v1/folders").json() == []
    assert auth_client.get("/api/v1/files").json() == []
    assert auth_client.get("/api/v1/jobs").json() == []

    # Direct UUID access returns 404/400 (never victim data)
    assert auth_client.get(f"/api/v1/files/{file_a.id}").status_code == 404
    assert auth_client.patch(f"/api/v1/files/{file_a.id}", json={"original_filename": "pwn.pdf"}, headers=hdr).status_code == 404
    assert auth_client.delete(f"/api/v1/files/{file_a.id}", headers=hdr).status_code == 404
    assert auth_client.post(f"/api/v1/files/{file_a.id}/download", headers=hdr).status_code == 404
    assert auth_client.delete(f"/api/v1/folders/{folder_a.id}", headers=hdr).status_code == 404
    assert auth_client.delete(f"/api/v1/channels/{ch_a.id}", headers=hdr).status_code == 404
    assert auth_client.get(f"/api/v1/uploads/{up_a.id}").status_code == 404
    assert auth_client.delete(f"/api/v1/uploads/{up_a.id}", headers=hdr).status_code == 404
    assert auth_client.get(f"/api/v1/jobs/{job_a.id}").status_code == 404
    assert auth_client.post(f"/api/v1/jobs/{job_a.id}/cancel", headers=hdr).status_code == 404

    # Security headers present on responses
    me = auth_client.get("/api/v1/auth/me")
    assert me.headers["X-Content-Type-Options"] == "nosniff"
    assert me.headers["X-Frame-Options"] == "DENY"
    assert me.headers["Referrer-Policy"] == "no-referrer"
    assert me.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"
    assert me.headers["Cross-Origin-Opener-Policy"] == "same-origin"
