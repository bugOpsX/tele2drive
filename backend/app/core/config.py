from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Telegram Drive"
    app_env: Literal["development", "test", "production"] = "development"
    app_debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    cors_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Security
    secret_key: str = "insecure-dev-placeholder-change-me"
    session_encryption_key: str = ""
    session_encryption_key_version: str = "v1"
    session_cookie_name: str = "tdrive_session"
    session_cookie_secure: bool = False
    session_ttl_hours: int = Field(default=168, ge=1, le=720)

    # Database
    database_url: str = "postgresql+psycopg://tdrive:tdrive@localhost:5432/telegram_drive"

    # Redis & Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # Telegram MTProto (server-side only; required starting Phase 3)
    telegram_api_id: int | None = None
    telegram_api_hash: str | None = None

    # Staging storage
    staging_backend: Literal["local", "s3"] = "local"
    staging_local_path: str = "/data/staging"
    staging_min_free_bytes: int = Field(default=2 * 1024 * 1024 * 1024, ge=0)
    staging_retention_minutes: int = Field(default=60, ge=1)

    # Optional S3 / MinIO settings
    s3_endpoint_url: str = "http://minio:9000"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "tdrive-staging"
    s3_region: str = "us-east-1"

    # Large file & browser upload defaults
    # Browser resumable part size (16 MiB default, max 64 MiB — strictly below Caddy 128 MB cap)
    upload_part_size_bytes: int = Field(
        default=16 * 1024 * 1024,
        ge=256 * 1024,
        le=64 * 1024 * 1024,
    )
    max_upload_size_bytes: int = Field(
        default=20 * 1024 * 1024 * 1024,
        ge=1 * 1024 * 1024,
    )
    # 512 MiB retry-friendly default for Telegram splitting (Phase 6)
    default_chunk_size_bytes: int = Field(
        default=512 * 1024 * 1024,
        ge=1 * 1024 * 1024,
    )

    @field_validator("telegram_api_id", mode="before")
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        if value == "":
            return None
        return value

    @property
    def cors_origins_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]
        if "*" in origins:
            raise ValueError("CORS_ALLOWED_ORIGINS must not contain '*' when credentials are enabled")
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
