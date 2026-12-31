import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class SetupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=256)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: str
    is_active: bool
    created_at: datetime


class AuthStatusResponse(BaseModel):
    initialized: bool
    authenticated: bool
    user: UserPublic | None = None
    csrf_token: str | None = None


class AuthSessionResponse(BaseModel):
    user: UserPublic
    csrf_token: str


class MessageResponse(BaseModel):
    message: str


class OwnerSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    preferred_chunk_bytes: int
    staging_retention_minutes: int
    theme_preference: Literal["system", "light", "dark"]
    max_concurrent_transfers: int
    updated_at: datetime


class OwnerSettingsUpdate(BaseModel):
    preferred_chunk_bytes: int | None = Field(default=None, ge=16 * 1024 * 1024, le=4 * 1024 * 1024 * 1024)
    staging_retention_minutes: int | None = Field(default=None, ge=5, le=1440)
    theme_preference: Literal["system", "light", "dark"] | None = None
    max_concurrent_transfers: int | None = Field(default=None, ge=1, le=5)


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    action: str
    resource_type: str | None
    resource_id: str | None
    ip_address: str | None
    details: dict[str, Any] | None
    created_at: datetime
