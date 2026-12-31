import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.security import utcnow
from app.models.storage import Job, UploadSession
from app.services.staging import StorageBackend, get_staging_backend
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def cleanup_expired_staging_sync(
    db: Session, *, staging: StorageBackend, retention_minutes: int | None = None
) -> dict[str, int]:
    """Expire stale open upload sessions and reap old download staging directories."""
    settings = get_settings()
    retention = retention_minutes if retention_minutes is not None else settings.staging_retention_minutes
    now = utcnow()
    cutoff = now - timedelta(minutes=retention)

    expired_uploads = 0
    removed_files = 0

    stale_sessions = db.scalars(
        select(UploadSession).where(
            UploadSession.status == "open",
            UploadSession.expires_at < now,
        )
    ).all()
    for session in stale_sessions:
        removed_files += staging.delete_prefix(session.staging_key)
        session.status = "expired"
        expired_uploads += 1

    reaped_downloads = 0
    stale_downloads = db.scalars(
        select(Job).where(
            Job.job_type == "download",
            Job.status.in_(("completed", "failed", "cancelled")),
            Job.completed_at.is_not(None),
            Job.completed_at < cutoff,
            Job.download_staging_key.is_not(None),
        )
    ).all()
    for job in stale_downloads:
        removed_files += staging.delete_prefix(f"downloads/{job.id}")
        job.download_staging_key = None
        reaped_downloads += 1

    db.commit()
    return {
        "expired_uploads": expired_uploads,
        "reaped_downloads": reaped_downloads,
        "removed_files": removed_files,
    }


@celery_app.task(name="app.workers.maintenance.ping")
def ping() -> str:
    """Simple connectivity check task for worker health verification."""
    return "pong"


@celery_app.task(name="app.workers.maintenance.cleanup_expired_staging")
def cleanup_expired_staging() -> dict[str, int]:
    db = get_session_factory()()
    try:
        staging = get_staging_backend()
        result = cleanup_expired_staging_sync(db, staging=staging)
        logger.info("Scheduled staging cleanup complete: %s", result)
        return result
    finally:
        db.close()
