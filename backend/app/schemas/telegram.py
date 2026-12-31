import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class TelegramStartRequest(BaseModel):
    phone: str = Field(min_length=7, max_length=24, description="Phone number in E.164 format, e.g. +15551234567")


class TelegramVerifyCodeRequest(BaseModel):
    code: str = Field(min_length=3, max_length=12)


class TelegramVerify2FARequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class TelegramAccountPublic(BaseModel):
    id: uuid.UUID
    tg_user_id: int | None
    username: str | None
    phone_masked: str
    is_premium: bool
    max_upload_bytes: int
    status: str
    last_verified_at: datetime | None


class TelegramStatusResponse(BaseModel):
    configured: bool
    connected: bool
    login_stage: Literal["none", "awaiting_code", "awaiting_2fa"] = "none"
    account: TelegramAccountPublic | None = None


class TelegramAuthStepResponse(BaseModel):
    status: Literal["awaiting_code", "awaiting_2fa", "connected"]
    message: str
    account: TelegramAccountPublic | None = None
