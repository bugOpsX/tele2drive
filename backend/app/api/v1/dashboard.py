from fastapi import APIRouter, Depends
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.channel import StorageChannel
from app.models.storage import Job, StoredFile
from app.models.telegram import TelegramAccount
from app.models.user import User
from app.schemas.drive import DashboardSummaryResponse, FileResponse

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

_ACTIVE_JOB_STATES = ("pending", "processing", "uploading", "downloading")


@router.get("/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    base_files = (
        StoredFile.owner_id == user.id,
        StoredFile.deleted_at.is_(None),
        StoredFile.status == "completed",
    )
    total_files = db.scalar(select(func.count(StoredFile.id)).where(*base_files)) or 0
    total_bytes = db.scalar(select(func.coalesce(func.sum(StoredFile.size_bytes), 0)).where(*base_files)) or 0
    chunked_count = (
        db.scalar(select(func.count(StoredFile.id)).where(*base_files, StoredFile.is_chunked.is_(True))) or 0
    )

    active_uploads = (
        db.scalar(
            select(func.count(Job.id)).where(
                Job.owner_id == user.id,
                Job.job_type == "upload",
                Job.status.in_(_ACTIVE_JOB_STATES),
            )
        )
        or 0
    )
    active_downloads = (
        db.scalar(
            select(func.count(Job.id)).where(
                Job.owner_id == user.id,
                Job.job_type == "download",
                Job.status.in_(_ACTIVE_JOB_STATES),
            )
        )
        or 0
    )
    failed_jobs = (
        db.scalar(select(func.count(Job.id)).where(Job.owner_id == user.id, Job.status == "failed")) or 0
    )

    tg = db.scalar(select(TelegramAccount).where(TelegramAccount.owner_id == user.id))
    default_ch = db.scalar(
        select(StorageChannel).where(
            StorageChannel.owner_id == user.id, StorageChannel.is_active_default.is_(True)
        )
    )

    recent_rows = db.scalars(
        select(StoredFile).where(*base_files).order_by(desc(StoredFile.created_at)).limit(6)
    ).all()

    return DashboardSummaryResponse(
        total_indexed_files=int(total_files),
        total_indexed_bytes=int(total_bytes),
        chunked_files_count=int(chunked_count),
        single_files_count=int(total_files) - int(chunked_count),
        active_uploads=int(active_uploads),
        active_downloads=int(active_downloads),
        failed_jobs=int(failed_jobs),
        telegram_connected=tg is not None and tg.status == "connected",
        telegram_is_premium=bool(tg.is_premium) if tg else False,
        telegram_max_upload_bytes=int(tg.max_upload_bytes) if tg else None,
        default_channel_title=default_ch.title if default_ch else None,
        recent_files=[FileResponse.model_validate(r) for r in recent_rows],
    )
