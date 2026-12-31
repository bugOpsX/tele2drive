import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_csrf
from app.core.database import get_db
from app.models.storage import UploadSession
from app.models.user import User, UserSession
from app.schemas.auth import MessageResponse
from app.schemas.uploads import (
    JobResponse,
    UploadCompleteResponse,
    UploadInitRequest,
    UploadPartResponse,
    UploadSessionResponse,
)
from app.services.audit import record_audit_event
from app.services.staging import StagingStorageError, StorageBackend, get_staging_backend
from app.services.uploads import (
    UploadValidationError,
    create_upload_session,
    finalize_upload_session_and_create_job,
    mark_part_received,
    part_staging_key,
)
from app.workers.upload import process_upload_job

router = APIRouter(prefix="/uploads", tags=["uploads"])


def enqueue_upload_task(job_id: uuid.UUID) -> str | None:
    task = process_upload_job.delay(str(job_id))
    return str(task.id)


@router.post("/init", response_model=UploadSessionResponse, status_code=status.HTTP_201_CREATED)
def init_upload(
    payload: UploadInitRequest,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    staging: StorageBackend = Depends(get_staging_backend),
) -> UploadSessionResponse:
    try:
        upload = create_upload_session(
            db,
            owner_id=user.id,
            filename=payload.filename,
            mime_type=payload.mime_type,
            total_size_bytes=payload.total_size_bytes,
            folder_id=payload.folder_id,
            storage_channel_id=payload.storage_channel_id,
            staging=staging,
        )
    except UploadValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_event(
        db,
        action="upload.initialized",
        owner_id=user.id,
        resource_type="upload_session",
        resource_id=str(upload.id),
        ip_address=get_client_ip(request),
        details={"filename": upload.filename, "total_size_bytes": upload.total_size_bytes},
    )
    return UploadSessionResponse.model_validate(upload)


@router.get("/{upload_id}", response_model=UploadSessionResponse)
def get_upload_status(
    upload_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UploadSessionResponse:
    upload = db.scalar(
        select(UploadSession).where(
            UploadSession.id == upload_id, UploadSession.owner_id == user.id
        )
    )
    if upload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload session not found.")
    return UploadSessionResponse.model_validate(upload)


@router.put("/{upload_id}/parts/{part_index}", response_model=UploadPartResponse)
async def upload_part(
    upload_id: uuid.UUID,
    part_index: int,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    staging: StorageBackend = Depends(get_staging_backend),
) -> UploadPartResponse:
    upload = db.scalar(
        select(UploadSession).where(
            UploadSession.id == upload_id, UploadSession.owner_id == user.id
        )
    )
    if upload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload session not found.")
    if upload.status != "open":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Upload session is '{upload.status}' and cannot accept parts.",
        )
    if part_index < 0 or part_index >= upload.total_parts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"part_index must be between 0 and {upload.total_parts - 1}.",
        )

    pkey = part_staging_key(upload, part_index)
    try:
        written = await staging.write_async_stream(
            pkey,
            request.stream(),
            max_bytes=upload.part_size_bytes,
        )
    except StagingStorageError as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc)) from exc

    upload = mark_part_received(db, upload, part_index)
    return UploadPartResponse(
        upload_id=upload.id,
        part_index=part_index,
        bytes_written=written,
        received_parts_count=len(upload.received_parts),
        total_parts=upload.total_parts,
    )


@router.post("/{upload_id}/complete", response_model=UploadCompleteResponse, status_code=status.HTTP_202_ACCEPTED)
def complete_upload(
    upload_id: uuid.UUID,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UploadCompleteResponse:
    try:
        upload, job = finalize_upload_session_and_create_job(
            db, owner_id=user.id, upload_id=upload_id
        )
    except UploadValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    task_id = enqueue_upload_task(job.id)
    job.celery_task_id = task_id
    db.commit()
    db.refresh(job)

    record_audit_event(
        db,
        action="upload.queued",
        owner_id=user.id,
        resource_type="job",
        resource_id=str(job.id),
        ip_address=get_client_ip(request),
        details={"upload_id": str(upload.id), "filename": upload.filename},
    )
    return UploadCompleteResponse(
        upload_id=upload.id,
        job=JobResponse.model_validate(job),
        message="Upload received and queued for Telegram storage processing.",
    )


@router.delete("/{upload_id}", response_model=MessageResponse)
def abort_upload(
    upload_id: uuid.UUID,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    staging: StorageBackend = Depends(get_staging_backend),
) -> MessageResponse:
    upload = db.scalar(
        select(UploadSession).where(
            UploadSession.id == upload_id, UploadSession.owner_id == user.id
        )
    )
    if upload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload session not found.")

    staging.delete_prefix(upload.staging_key)
    upload.status = "aborted"
    db.commit()

    record_audit_event(
        db,
        action="upload.aborted",
        owner_id=user.id,
        resource_type="upload_session",
        resource_id=str(upload.id),
        ip_address=get_client_ip(request),
    )
    return MessageResponse(message="Upload aborted and staged parts removed.")
