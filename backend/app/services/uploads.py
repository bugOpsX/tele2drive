import math
import os
import re
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import utcnow
from app.models.channel import StorageChannel
from app.models.storage import Job, UploadSession
from app.services.staging import StorageBackend

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class UploadValidationError(Exception):
    """Raised when an upload request fails validation or capacity checks."""


def sanitize_filename(raw: str) -> str:
    """Strip directory traversal, null bytes, and control characters from user filenames."""
    cleaned = raw.replace("\\", "/")
    cleaned = os.path.basename(cleaned)
    cleaned = _CONTROL_CHARS.sub("", cleaned).strip()
    if not cleaned or cleaned in {".", ".."}:
        raise UploadValidationError("Invalid filename.")
    return cleaned[:255]


def resolve_upload_channel(
    db: Session, owner_id: uuid.UUID, channel_id: uuid.UUID | None
) -> StorageChannel:
    if channel_id is not None:
        channel = db.scalar(
            select(StorageChannel).where(
                StorageChannel.id == channel_id,
                StorageChannel.owner_id == owner_id,
            )
        )
        if channel is None:
            raise UploadValidationError("Selected storage channel not found.")
        return channel

    default_channel = db.scalar(
        select(StorageChannel).where(
            StorageChannel.owner_id == owner_id,
            StorageChannel.is_active_default.is_(True),
        )
    )
    if default_channel is None:
        raise UploadValidationError(
            "No default private storage channel configured. Create or connect one in Telegram Connection."
        )
    return default_channel


def create_upload_session(
    db: Session,
    *,
    owner_id: uuid.UUID,
    filename: str,
    mime_type: str,
    total_size_bytes: int,
    folder_id: uuid.UUID | None,
    storage_channel_id: uuid.UUID | None,
    staging: StorageBackend,
) -> UploadSession:
    settings = get_settings()
    safe_name = sanitize_filename(filename)

    if total_size_bytes <= 0:
        raise UploadValidationError("File size must be greater than zero.")
    if total_size_bytes > settings.max_upload_size_bytes:
        raise UploadValidationError(
            f"File exceeds maximum configured upload size ({settings.max_upload_size_bytes} bytes)."
        )

    free = staging.free_bytes()
    if free < settings.staging_min_free_bytes + total_size_bytes:
        raise UploadValidationError("Insufficient temporary staging disk space on server.")

    channel = resolve_upload_channel(db, owner_id, storage_channel_id)
    part_size = settings.upload_part_size_bytes
    total_parts = max(1, math.ceil(total_size_bytes / part_size))
    session_id = uuid.uuid4()

    session = UploadSession(
        id=session_id,
        owner_id=owner_id,
        folder_id=folder_id,
        storage_channel_id=channel.id,
        filename=safe_name,
        mime_type=(mime_type or "application/octet-stream")[:255],
        total_size_bytes=total_size_bytes,
        part_size_bytes=part_size,
        total_parts=total_parts,
        received_parts=[],
        staging_key=f"uploads/{session_id}",
        status="open",
        expires_at=utcnow() + timedelta(hours=24),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def part_staging_key(session: UploadSession, part_index: int) -> str:
    return f"{session.staging_key}/parts/{part_index}"


def assembled_staging_key(session: UploadSession) -> str:
    return f"{session.staging_key}/assembled"


def mark_part_received(db: Session, session: UploadSession, part_index: int) -> UploadSession:
    parts = set(session.received_parts or [])
    parts.add(part_index)
    session.received_parts = sorted(parts)
    db.commit()
    db.refresh(session)
    return session


def finalize_upload_session_and_create_job(
    db: Session, *, owner_id: uuid.UUID, upload_id: uuid.UUID
) -> tuple[UploadSession, Job]:
    session = db.scalar(
        select(UploadSession).where(
            UploadSession.id == upload_id,
            UploadSession.owner_id == owner_id,
        )
    )
    if session is None:
        raise UploadValidationError("Upload session not found.")
    if session.status != "open":
        raise UploadValidationError(f"Upload session is already in state '{session.status}'.")

    expected = set(range(session.total_parts))
    received = set(session.received_parts or [])
    missing = sorted(expected - received)
    if missing:
        raise UploadValidationError(
            f"Upload incomplete; missing {len(missing)} part(s): {missing[:5]}"
        )

    session.status = "queued"
    job = Job(
        owner_id=owner_id,
        upload_session_id=session.id,
        job_type="upload",
        status="pending",
        bytes_processed=0,
        bytes_total=session.total_size_bytes,
        attempt_count=0,
    )
    db.add(job)
    db.commit()
    db.refresh(session)
    db.refresh(job)
    return session, job
