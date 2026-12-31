import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ChannelCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=128)
    about: str = Field(default="Private Telegram Drive storage channel", max_length=255)


class ChannelConnectRequest(BaseModel):
    identifier: str = Field(
        min_length=3,
        max_length=256,
        description="Private channel numeric ID (e.g. -1001234567890) or invite link.",
    )


class StorageChannelPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tg_channel_id: int
    title: str
    is_private: bool
    is_active_default: bool
    permission_status: str
    verified_at: datetime | None
    created_at: datetime
