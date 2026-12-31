from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.database import check_database_health
from app.core.redis import check_redis_health

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    app: str
    environment: str
    database: str
    redis: str


@router.get("/health", response_model=HealthResponse)
def health_check(response: Response) -> HealthResponse:
    """Readiness and liveness endpoint reporting dependency health without secrets."""
    settings = get_settings()
    db_ok = check_database_health()
    redis_ok = check_redis_health()
    all_ok = db_ok and redis_ok

    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if all_ok else "degraded",
        app=settings.app_name,
        environment=settings.app_env,
        database="ok" if db_ok else "unavailable",
        redis="ok" if redis_ok else "unavailable",
    )
