import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_csrf
from app.core.database import get_db
from app.core.security import utcnow
from app.models.storage import Job, UploadSession
from app.models.user import User, UserSession
from app.schemas.uploads import JobResponse
from app.services.audit import record_audit_event
from app.services.staging import StorageBackend, get_staging_backend
from app.workers.download import process_download_job
from app.workers.upload import process_upload_job

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=list[JobResponse])
def list_jobs(
    job_type: str | None = Query(default=None),
    job_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobResponse]:
    stmt = select(Job).where(Job.owner_id == user.id)
    if job_type:
        stmt = stmt.where(Job.job_type == job_type)
    if job_status:
        stmt = stmt.where(Job.status == job_status)
    stmt = stmt.order_by(desc(Job.created_at)).limit(limit)
    return [JobResponse.model_validate(j) for j in db.scalars(stmt).all()]


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobResponse:
    job = db.scalar(select(Job).where(Job.id == job_id, Job.owner_id == user.id))
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return JobResponse.model_validate(job)


@router.post("/{job_id}/retry", response_model=JobResponse)
def retry_job(
    job_id: uuid.UUID,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobResponse:
    job = db.scalar(select(Job).where(Job.id == job_id, Job.owner_id == user.id))
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    if job.status not in {"failed", "cancelled"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot retry job in status '{job.status}'.",
        )
    job.status = "pending"
    job.last_error = None
    job.completed_at = None
    if job.job_type == "upload":
        task = process_upload_job.delay(str(job.id))
        job.celery_task_id = str(task.id)
    elif job.job_type == "download":
        task = process_download_job.delay(str(job.id))
        job.celery_task_id = str(task.id)
    db.commit()
    db.refresh(job)

    record_audit_event(
        db,
        action="job.retried",
        owner_id=user.id,
        resource_type="job",
        resource_id=str(job.id),
        ip_address=get_client_ip(request),
    )
    return JobResponse.model_validate(job)


@router.post("/{job_id}/cancel", response_model=JobResponse)
def cancel_job(
    job_id: uuid.UUID,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    staging: StorageBackend = Depends(get_staging_backend),
) -> JobResponse:
    job = db.scalar(select(Job).where(Job.id == job_id, Job.owner_id == user.id))
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    if job.status == "completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Job already completed.")

    job.status = "cancelled"
    job.completed_at = utcnow()
    if job.upload_session_id:
        upload = db.get(UploadSession, job.upload_session_id)
        if upload and upload.status != "completed":
            staging.delete_prefix(upload.staging_key)
            upload.status = "cancelled"
    db.commit()
    db.refresh(job)

    record_audit_event(
        db,
        action="job.cancelled",
        owner_id=user.id,
        resource_type="job",
        resource_id=str(job.id),
        ip_address=get_client_ip(request),
    )
    return JobResponse.model_validate(job)
