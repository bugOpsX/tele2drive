import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_csrf
from app.core.database import get_db
from app.core.security import utcnow
from app.models.storage import FileChunk, Job, StoredFile
from app.models.user import User, UserSession
from app.schemas.auth import MessageResponse
from app.schemas.drive import (
    FileChunkSummary,
    FileDetailResponse,
    FileResponse,
    FileUpdateRequest,
)
from app.schemas.uploads import JobResponse
from app.services.audit import record_audit_event
from app.services.staging import StorageBackend, get_staging_backend
from app.services.uploads import UploadValidationError, sanitize_filename
from app.workers.download import process_download_job

router = APIRouter(prefix="/files", tags=["files"])


def enqueue_download_task(job_id: uuid.UUID) -> str | None:
    task = process_download_job.delay(str(job_id))
    return str(task.id)


@router.get("", response_model=list[FileResponse])
def list_files(
    q: str | None = Query(default=None),
    folder_id: uuid.UUID | None = Query(default=None),
    root_only: bool = Query(default=False),
    file_status: str | None = Query(default=None, alias="status"),
    sort: str = Query(default="newest"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FileResponse]:
    stmt = select(StoredFile).where(
        StoredFile.owner_id == user.id,
        StoredFile.deleted_at.is_(None),
    )
    if q:
        stmt = stmt.where(StoredFile.original_filename.ilike(f"%{q.strip()}%"))
    if folder_id is not None:
        stmt = stmt.where(StoredFile.folder_id == folder_id)
    elif root_only:
        stmt = stmt.where(StoredFile.folder_id.is_(None))
    if file_status:
        stmt = stmt.where(StoredFile.status == file_status)

    if sort == "name":
        stmt = stmt.order_by(asc(StoredFile.original_filename))
    elif sort == "size":
        stmt = stmt.order_by(desc(StoredFile.size_bytes))
    else:
        stmt = stmt.order_by(desc(StoredFile.created_at))

    rows = db.scalars(stmt.limit(limit).offset(offset)).all()
    return [FileResponse.model_validate(r) for r in rows]


@router.get("/{file_id}", response_model=FileDetailResponse)
def get_file_detail(
    file_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileDetailResponse:
    row = db.scalar(
        select(StoredFile).where(
            StoredFile.id == file_id,
            StoredFile.owner_id == user.id,
            StoredFile.deleted_at.is_(None),
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    chunks = db.scalars(
        select(FileChunk).where(FileChunk.file_id == row.id).order_by(FileChunk.chunk_index.asc())
    ).all()
    return FileDetailResponse(
        **FileResponse.model_validate(row).model_dump(),
        manifest_version=row.manifest_version,
        chunks=[FileChunkSummary.model_validate(c) for c in chunks],
    )


@router.patch("/{file_id}", response_model=FileResponse)
def update_file(
    file_id: uuid.UUID,
    payload: FileUpdateRequest,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    row = db.scalar(
        select(StoredFile).where(
            StoredFile.id == file_id,
            StoredFile.owner_id == user.id,
            StoredFile.deleted_at.is_(None),
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    if payload.original_filename is not None:
        try:
            row.original_filename = sanitize_filename(payload.original_filename)
        except UploadValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if "folder_id" in payload.model_fields_set:
        row.folder_id = payload.folder_id
    db.commit()
    db.refresh(row)
    return FileResponse.model_validate(row)


@router.delete("/{file_id}", response_model=MessageResponse)
def delete_file(
    file_id: uuid.UUID,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    row = db.scalar(
        select(StoredFile).where(
            StoredFile.id == file_id,
            StoredFile.owner_id == user.id,
            StoredFile.deleted_at.is_(None),
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    row.deleted_at = utcnow()
    db.commit()
    record_audit_event(
        db,
        action="file.deleted",
        owner_id=user.id,
        resource_type="file",
        resource_id=str(row.id),
        ip_address=get_client_ip(request),
        details={"filename": row.original_filename},
    )
    return MessageResponse(message="File removed from index. Original Telegram messages were preserved.")


@router.post("/{file_id}/download", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
def request_file_download(
    file_id: uuid.UUID,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobResponse:
    row = db.scalar(
        select(StoredFile).where(
            StoredFile.id == file_id,
            StoredFile.owner_id == user.id,
            StoredFile.deleted_at.is_(None),
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    if row.status != "completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="File upload is not completed yet.")

    job = Job(
        owner_id=user.id,
        file_id=row.id,
        job_type="download",
        status="pending",
        bytes_processed=0,
        bytes_total=row.size_bytes,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    task_id = enqueue_download_task(job.id)
    job.celery_task_id = task_id
    db.commit()
    db.refresh(job)

    record_audit_event(
        db,
        action="file.download_requested",
        owner_id=user.id,
        resource_type="file",
        resource_id=str(row.id),
        ip_address=get_client_ip(request),
        details={"job_id": str(job.id)},
    )
    return JobResponse.model_validate(job)


@router.get("/{file_id}/download/{job_id}/stream")
def stream_downloaded_file(
    file_id: uuid.UUID,
    job_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    staging: StorageBackend = Depends(get_staging_backend),
) -> StreamingResponse:
    job = db.scalar(
        select(Job).where(
            Job.id == job_id,
            Job.file_id == file_id,
            Job.owner_id == user.id,
            Job.job_type == "download",
        )
    )
    if job is None or job.status != "completed" or not job.download_staging_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Download artifact not ready.")

    row = db.get(StoredFile, file_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    if not staging.exists(job.download_staging_key):
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Staged download already cleaned up.")

    safe_name = (
        row.original_filename.replace('"', "")
        .replace("\r", "")
        .replace("\n", "")
        .replace(";", "_")
        .replace("/", "_")
        .replace("\\", "_")
    )
    prefix = f"downloads/{job.id}"
    background_tasks.add_task(staging.delete_prefix, prefix)

    headers = {
        "Content-Disposition": f'attachment; filename="{safe_name}"',
        "Content-Length": str(staging.size(job.download_staging_key)),
    }
    return StreamingResponse(
        staging.open_stream(job.download_staging_key, chunk_size=1024 * 1024),
        media_type=row.mime_type or "application/octet-stream",
        headers=headers,
    )
