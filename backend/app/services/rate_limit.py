import logging

from fastapi import HTTPException, status

from app.core.redis import get_redis_client

logger = logging.getLogger(__name__)


def check_rate_limit(bucket: str, key: str, max_attempts: int, window_seconds: int) -> None:
    """Redis-backed fixed-window rate limiter. Raises HTTP 429 when limit exceeded."""
    redis_key = f"rl:{bucket}:{key}"
    try:
        client = get_redis_client()
        current = client.incr(redis_key)
        if current == 1:
            client.expire(redis_key, window_seconds)
        if current > max_attempts:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many attempts. Please wait and try again.",
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Rate limiter Redis check failed (bucket=%s): %s", bucket, exc)
