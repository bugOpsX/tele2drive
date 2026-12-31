import asyncio
import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import decrypt_secret
from app.core.database import get_session_factory
from app.core.security import utcnow
from app.models.channel import StorageChannel
from app.models.storage import FileChunk, Job, StoredFile
from app.models.telegram import TelegramAccount
from app.services.events import publish_job_event
from app.services.file_processing import IntegrityError, reconstruct_file, sha256_file
from app.services.staging import StorageBackend, get_staging_backend
from app.services.telegram.client import (
    TelegramClientAdapter,
    TelegramFloodWaitError,
    TelethonClientAdapter,
)
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def process_download_job_sync(
    db: Session,
    *,
    job_id: uuid.UUID,
    staging: StorageBackend,
    adapter: TelegramClientAdapter,
) -> Job:
    settings = get_settings()
    job = db.get(Job, job_id)
    if job is None:
        raise ValueError(f"Job {job_id} not found")
    if job.status == "cancelled":
        return job

    stored_file = db.get(StoredFile, job.file_id) if job.file_id else None
    if stored_file is None or stored_file.deleted_at is not None:
        job.status = "failed"
        job.last_error = "File record not found or deleted."
        job.completed_at = utcnow()
        db.commit()
        return job

    job.status = "downloading"
    job.attempt_count += 1
    job.started_at = utcnow()
    job.last_error = None
    job.bytes_total = stored_file.size_bytes
    db.commit()

    staging_prefix = f"downloads/{job.id}"
    output_key = f"{staging_prefix}/output"
    output_path = staging.resolve_path(output_key)

    try:
        account = db.query(TelegramAccount).filter(TelegramAccount.owner_id == job.owner_id).first()
        if account is None or account.status != "connected":
            raise RuntimeError("No connected Telegram account found.")

        channel = db.get(StorageChannel, stored_file.storage_channel_id)
        if channel is None:
            raise RuntimeError("Storage channel for this file is no longer registered.")

        session_string = decrypt_secret(account.encrypted_session, settings.session_encryption_key)

        if not stored_file.is_chunked:
            if stored_file.single_tg_message_id is None:
                raise RuntimeError("File is missing its Telegram message reference.")
            asyncio.run(
                adapter.download_message_media(
                    session_string=session_string,
                    tg_channel_id=channel.tg_channel_id,
                    tg_access_hash=channel.tg_access_hash,
                    tg_message_id=stored_file.single_tg_message_id,
                    dest_path=output_path,
                )
            )
            actual_size, actual_sha = sha256_file(output_path)
            if stored_file.sha256 and actual_sha != stored_file.sha256:
                raise IntegrityError(
                    f"Downloaded file SHA-256 mismatch (expected {stored_file.sha256}, got {actual_sha})."
                )
            job.bytes_processed = actual_size
        else:
            chunks = db.scalars(
                select(FileChunk)
                .where(FileChunk.file_id == stored_file.id)
                .order_by(FileChunk.chunk_index.asc())
            ).all()
            if not chunks or len(chunks) != stored_file.chunk_count:
                raise RuntimeError("Chunk metadata is incomplete; cannot reconstruct file.")

            chunk_paths = []
            expected_hashes = []
            processed = 0
            for chunk in chunks:
                if chunk.tg_message_id is None:
                    raise RuntimeError(f"Chunk {chunk.chunk_index} is missing its Telegram message ID.")
                c_key = f"{staging_prefix}/chunks/chunk-{chunk.chunk_index:05d}"
                c_path = staging.resolve_path(c_key)
                asyncio.run(
                    adapter.download_message_media(
                        session_string=session_string,
                        tg_channel_id=channel.tg_channel_id,
                        tg_access_hash=channel.tg_access_hash,
                        tg_message_id=chunk.tg_message_id,
                        dest_path=c_path,
                    )
                )
                chunk_paths.append(c_path)
                expected_hashes.append(chunk.sha256)
                processed += chunk.size_bytes
                job.bytes_processed = processed
                db.commit()

            reconstruct_file(
                chunk_paths,
                output_path,
                expected_chunk_sha256s=expected_hashes,
                expected_total_sha256=stored_file.sha256,
                expected_total_size=stored_file.size_bytes,
            )
            # Clean raw chunk files immediately after verified reconstruction
            staging.delete_prefix(f"{staging_prefix}/chunks")

        job.download_staging_key = output_key
        job.bytes_processed = stored_file.size_bytes
        job.status = "completed"
        job.completed_at = utcnow()
        db.commit()
        publish_job_event(
            job.owner_id,
            job_id=job.id,
            job_type=job.job_type,
            status="completed",
            bytes_processed=stored_file.size_bytes,
            bytes_total=stored_file.size_bytes,
        )
        return job

    except TelegramFloodWaitError as exc:
        logger.warning("FloodWait on download job %s: %ss", job.id, exc.seconds)
        job.status = "failed"
        job.last_error = str(exc)
        job.completed_at = utcnow()
        db.commit()
        raise
    except Exception as exc:
        logger.exception("Download job %s failed", job.id)
        staging.delete_prefix(staging_prefix)
        job.status = "failed"
        job.last_error = str(exc)[:500]
        job.completed_at = utcnow()
        db.commit()
        publish_job_event(
            job.owner_id,
            job_id=job.id,
            job_type=job.job_type,
            status="failed",
            bytes_processed=job.bytes_processed,
            bytes_total=job.bytes_total,
            error=job.last_error,
        )
        return job


@celery_app.task(
    bind=True,
    name="app.workers.download.process_download_job",
    max_retries=3,
    default_retry_delay=30,
)
def process_download_job(self, job_id_str: str) -> dict[str, str]:  # type: ignore[no-untyped-def]
    db = get_session_factory()()
    try:
        staging = get_staging_backend()
        adapter = TelethonClientAdapter()
        try:
            job = process_download_job_sync(
                db,
                job_id=uuid.UUID(job_id_str),
                staging=staging,
                adapter=adapter,
            )
            return {"job_id": str(job.id), "status": job.status}
        except TelegramFloodWaitError as exc:
            raise self.retry(countdown=min(exc.seconds + 5, 3600), exc=exc)
    finally:
        db.close()
