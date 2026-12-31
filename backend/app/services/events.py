import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.redis import get_redis_client

logger = logging.getLogger(__name__)


def job_events_channel(owner_id: uuid.UUID) -> str:
    return f"jobs:{owner_id}"


def publish_job_event(
    owner_id: uuid.UUID,
    *,
    job_id: uuid.UUID,
    job_type: str,
    status: str,
    bytes_processed: int = 0,
    bytes_total: int = 0,
    error: str | None = None,
) -> None:
    """Publish a structured job progress/status event to Redis Pub/Sub (best-effort)."""
    payload: dict[str, Any] = {
        "event": "job.updated",
        "job_id": str(job_id),
        "job_type": job_type,
        "status": status,
        "bytes_processed": bytes_processed,
        "bytes_total": bytes_total,
        "error": error,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    try:
        client = get_redis_client()
        client.publish(job_events_channel(owner_id), json.dumps(payload))
    except Exception as exc:
        logger.debug("Failed to publish job event (non-fatal): %s", exc)
