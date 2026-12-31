from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "telegram_drive",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.maintenance", "app.workers.upload", "app.workers.download"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_routes={
        "app.workers.upload.*": {"queue": "uploads"},
        "app.workers.download.*": {"queue": "downloads"},
        "app.workers.maintenance.*": {"queue": "maintenance"},
    },
    beat_schedule={
        "cleanup-expired-staging": {
            "task": "app.workers.maintenance.cleanup_expired_staging",
            "schedule": 1800.0,
        },
    },
)
