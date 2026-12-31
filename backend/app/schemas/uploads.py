import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UploadInitRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=512)
    mime_type: str = Field(default="application/octet-stream", max_length=255)
    total_size_bytes: int = Field(gt=0)
    folder_id: uuid.UUID | None = None
    storage_channel_id: uuid.UUID | None = None


class UploadSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    mime_type: str
    total_size_bytes: int
    part_size_bytes: int
    total_parts: int
    received_parts: list[int]
    status: str
    storage_channel_id: uuid.UUID
    expires_at: datetime


class UploadPartResponse(BaseModel):
    upload_id: uuid.UUID
    part_index: int
    bytes_written: int
    received_parts_count: int
    total_parts: int


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_id: uuid.UUID | None
    upload_session_id: uuid.UUID | None
    job_type: str
    status: str
    bytes_processed: int
    bytes_total: int
    attempt_count: int
    last_error: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class UploadCompleteResponse(BaseModel):
    upload_id: uuid.UUID
    job: JobResponse
    message: str
