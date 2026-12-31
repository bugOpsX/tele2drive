import logging

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.maintenance.ping")
def ping() -> str:
    """Simple connectivity check task for worker health verification."""
    return "pong"


@celery_app.task(name="app.workers.maintenance.cleanup_expired_staging")
def cleanup_expired_staging() -> dict[str, int]:
    """Placeholder periodic task; full DB-aware orphan reaping added in Phase 5."""
    logger.info("Scheduled staging cleanup tick (no-op in Phase 1 foundation)")
    return {"removed_files": 0}
