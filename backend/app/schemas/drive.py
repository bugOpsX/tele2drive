import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class FolderCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    parent_id: uuid.UUID | None = None


class FolderUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    parent_id: uuid.UUID | None = None


class FolderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    parent_id: uuid.UUID | None
    name: str
    normalized_path: str
    created_at: datetime


class FileUpdateRequest(BaseModel):
    original_filename: str | None = Field(default=None, min_length=1, max_length=255)
    folder_id: uuid.UUID | None = None


class FileChunkSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chunk_index: int
    size_bytes: int
    sha256: str
    status: str


class FileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    folder_id: uuid.UUID | None
    storage_channel_id: uuid.UUID
    original_filename: str
    mime_type: str
    size_bytes: int
    sha256: str | None
    is_chunked: bool
    chunk_count: int
    status: str
    created_at: datetime


class FileDetailResponse(FileResponse):
    manifest_version: int | None
    chunks: list[FileChunkSummary] = []


class DashboardSummaryResponse(BaseModel):
    total_indexed_files: int
    total_indexed_bytes: int
    chunked_files_count: int
    single_files_count: int
    active_uploads: int
    active_downloads: int
    failed_jobs: int
    telegram_connected: bool
    telegram_is_premium: bool
    telegram_max_upload_bytes: int | None
    default_channel_title: str | None
    recent_files: list[FileResponse]
