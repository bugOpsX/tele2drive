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
from app.models.settings import OwnerSettings
from app.models.storage import FileChunk, Folder, Job, StoredFile, UploadSession
from app.models.telegram import TelegramAccount
from app.services.events import publish_job_event
from app.services.file_processing import split_file
from app.services.manifest import MANIFEST_VERSION, ManifestChunk, build_manifest_v1, serialize_manifest
from app.services.staging import StorageBackend, get_staging_backend
from app.services.telegram.client import (
    TelegramClientAdapter,
    TelegramFloodWaitError,
    TelethonClientAdapter,
)
from app.services.uploads import assembled_staging_key, part_staging_key
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _determine_chunk_size(db: Session, owner_id: uuid.UUID, max_upload_bytes: int) -> int:
    owner_cfg = db.get(OwnerSettings, owner_id)
    preferred = owner_cfg.preferred_chunk_bytes if owner_cfg else get_settings().default_chunk_size_bytes
    # Keep a small safety margin below Telegram's hard per-file limit (at most 95%).
    safe_ceiling = max(1, int(max_upload_bytes * 0.95))
    return min(preferred, safe_ceiling)


def _upload_chunked_file(
    db: Session,
    *,
    job: Job,
    upload: UploadSession,
    stored_file: StoredFile,
    channel: StorageChannel,
    session_string: str,
    actual_size: int,
    sha256_hex: str,
    max_upload_bytes: int,
    staging: StorageBackend,
    adapter: TelegramClientAdapter,
) -> None:
    chunk_size = _determine_chunk_size(db, job.owner_id, max_upload_bytes)
    source_path = staging.resolve_path(assembled_staging_key(upload))
    chunks_dir = staging.resolve_path(f"{upload.staging_key}/tg_chunks")
    chunk_specs = split_file(source_path, chunks_dir, chunk_size_bytes=chunk_size)

    stored_file.is_chunked = True
    stored_file.chunk_count = len(chunk_specs)
    db.commit()

    # Load any already-uploaded chunks for resume-on-retry
    existing_rows = {
        row.chunk_index: row
        for row in db.scalars(select(FileChunk).where(FileChunk.file_id == stored_file.id)).all()
    }

    manifest_chunks: list[ManifestChunk] = []
    processed = 0

    for spec in chunk_specs:
        row = existing_rows.get(spec.index)
        if row is None:
            row = FileChunk(
                file_id=stored_file.id,
                chunk_index=spec.index,
                size_bytes=spec.size_bytes,
                sha256=spec.sha256,
                status="pending",
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            existing_rows[spec.index] = row

        if row.status == "uploaded" and row.tg_message_id is not None:
            processed += spec.size_bytes
            manifest_chunks.append(
                ManifestChunk(
                    index=spec.index,
                    size_bytes=row.size_bytes,
                    sha256=row.sha256,
                    tg_message_id=row.tg_message_id,
                )
            )
            continue

        chunk_name = f"{upload.filename}.part{spec.index + 1:03d}of{len(chunk_specs):03d}"
        res = asyncio.run(
            adapter.upload_file(
                session_string=session_string,
                tg_channel_id=channel.tg_channel_id,
                tg_access_hash=channel.tg_access_hash,
                file_path=spec.path,
                filename=chunk_name,
                caption=f"{upload.filename} [part {spec.index + 1}/{len(chunk_specs)}]",
            )
        )
        row.tg_message_id = res.tg_message_id
        row.tg_document_id = res.tg_document_id
        row.status = "uploaded"
        row.uploaded_at = utcnow()
        processed += spec.size_bytes
        job.bytes_processed = processed
        db.commit()
        publish_job_event(
            job.owner_id,
            job_id=job.id,
            job_type=job.job_type,
            status=job.status,
            bytes_processed=job.bytes_processed,
            bytes_total=job.bytes_total,
        )

        manifest_chunks.append(
            ManifestChunk(
                index=spec.index,
                size_bytes=spec.size_bytes,
                sha256=spec.sha256,
                tg_message_id=res.tg_message_id,
            )
        )

    # Upload JSON manifest ONLY after all chunks succeeded
    folder_path = "/"
    if upload.folder_id:
        folder = db.get(Folder, upload.folder_id)
        if folder:
            folder_path = folder.normalized_path

    manifest = build_manifest_v1(
        file_id=stored_file.id,
        original_filename=upload.filename,
        relative_folder_path=folder_path,
        original_size_bytes=actual_size,
        original_sha256=sha256_hex,
        storage_channel_id=channel.tg_channel_id,
        chunks=manifest_chunks,
    )
    manifest_key = f"{upload.staging_key}/manifest.json"
    staging.write_bytes(manifest_key, serialize_manifest(manifest))
    manifest_res = asyncio.run(
        adapter.upload_file(
            session_string=session_string,
            tg_channel_id=channel.tg_channel_id,
            tg_access_hash=channel.tg_access_hash,
            file_path=staging.resolve_path(manifest_key),
            filename=f"{upload.filename}.tdrive-manifest.json",
            caption=f"{upload.filename} [manifest v{MANIFEST_VERSION}]",
        )
    )
    stored_file.manifest_tg_message_id = manifest_res.tg_message_id
    stored_file.manifest_version = MANIFEST_VERSION


def process_upload_job_sync(
    db: Session,
    *,
    job_id: uuid.UUID,
    staging: StorageBackend,
    adapter: TelegramClientAdapter,
) -> Job:
    """Core upload worker logic (reusable from Celery task and unit/integration tests)."""
    settings = get_settings()
    job = db.get(Job, job_id)
    if job is None:
        raise ValueError(f"Job {job_id} not found")
    if job.status == "cancelled":
        return job

    upload = db.get(UploadSession, job.upload_session_id) if job.upload_session_id else None
    if upload is None:
        job.status = "failed"
        job.last_error = "Upload session record is missing."
        job.completed_at = utcnow()
        db.commit()
        return job

    job.status = "processing"
    job.attempt_count += 1
    job.started_at = utcnow()
    job.last_error = None
    db.commit()

    try:
        account = db.query(TelegramAccount).filter(TelegramAccount.owner_id == job.owner_id).first()
        if account is None or account.status != "connected":
            raise RuntimeError("No connected Telegram account found.")

        channel = db.get(StorageChannel, upload.storage_channel_id)
        if channel is None:
            raise RuntimeError("Target storage channel no longer exists.")

        # 1. Stream-assemble browser parts & compute SHA-256 (bounded memory)
        target_key = assembled_staging_key(upload)
        if staging.exists(target_key):
            # Reuse already-assembled file on retry
            from app.services.file_processing import sha256_file

            actual_size, sha256_hex = sha256_file(staging.resolve_path(target_key))
        else:
            part_keys = [part_staging_key(upload, idx) for idx in range(upload.total_parts)]
            actual_size, sha256_hex = staging.assemble_and_hash(part_keys, target_key)

        if actual_size != upload.total_size_bytes:
            raise RuntimeError(
                f"Assembled file size ({actual_size}) does not match declared size ({upload.total_size_bytes})."
            )

        # 2. Create or reuse StoredFile metadata row
        stored_file = db.get(StoredFile, job.file_id) if job.file_id else None
        if stored_file is None:
            stored_file = StoredFile(
                owner_id=job.owner_id,
                folder_id=upload.folder_id,
                storage_channel_id=channel.id,
                original_filename=upload.filename,
                mime_type=upload.mime_type,
                size_bytes=actual_size,
                sha256=sha256_hex,
                is_chunked=actual_size > account.max_upload_bytes,
                chunk_count=1,
                status="uploading",
            )
            db.add(stored_file)
            db.flush()
            job.file_id = stored_file.id
        else:
            stored_file.sha256 = sha256_hex
            stored_file.status = "uploading"

        job.status = "uploading"
        job.bytes_total = actual_size
        db.commit()

        session_string = decrypt_secret(account.encrypted_session, settings.session_encryption_key)

        # 3. Upload single file or split into chunks + manifest v1
        if actual_size <= account.max_upload_bytes:
            file_path = staging.resolve_path(target_key)
            result = asyncio.run(
                adapter.upload_file(
                    session_string=session_string,
                    tg_channel_id=channel.tg_channel_id,
                    tg_access_hash=channel.tg_access_hash,
                    file_path=file_path,
                    filename=upload.filename,
                    caption=upload.filename,
                )
            )
            stored_file.single_tg_message_id = result.tg_message_id
            stored_file.is_chunked = False
            stored_file.chunk_count = 1
        else:
            _upload_chunked_file(
                db,
                job=job,
                upload=upload,
                stored_file=stored_file,
                channel=channel,
                session_string=session_string,
                actual_size=actual_size,
                sha256_hex=sha256_hex,
                max_upload_bytes=account.max_upload_bytes,
                staging=staging,
                adapter=adapter,
            )

        # 4. Mark completed ONLY after Telegram upload (and manifest for chunked) succeeds
        stored_file.status = "completed"
        upload.status = "completed"
        job.bytes_processed = actual_size
        job.status = "completed"
        job.completed_at = utcnow()
        db.commit()
        publish_job_event(
            job.owner_id,
            job_id=job.id,
            job_type=job.job_type,
            status="completed",
            bytes_processed=actual_size,
            bytes_total=actual_size,
        )

        # 5. Clean temporary staging files
        staging.delete_prefix(upload.staging_key)
        return job

    except TelegramFloodWaitError as exc:
        logger.warning("FloodWait on job %s: %ss", job.id, exc.seconds)
        job.status = "failed"
        job.last_error = str(exc)
        job.completed_at = utcnow()
        db.commit()
        raise
    except Exception as exc:
        logger.exception("Upload job %s failed", job.id)
        job.status = "failed"
        job.last_error = str(exc)[:500]
        job.completed_at = utcnow()
        if job.file_id:
            sf = db.get(StoredFile, job.file_id)
            if sf:
                sf.status = "failed"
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
    name="app.workers.upload.process_upload_job",
    max_retries=3,
    default_retry_delay=30,
)
def process_upload_job(self, job_id_str: str) -> dict[str, str]:  # type: ignore[no-untyped-def]
    db = get_session_factory()()
    try:
        staging = get_staging_backend()
        adapter = TelethonClientAdapter()
        try:
            job = process_upload_job_sync(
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
