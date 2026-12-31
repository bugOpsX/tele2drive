import json
import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, Field

MANIFEST_VERSION = 1


class ManifestChunk(BaseModel):
    index: int = Field(ge=0)
    size_bytes: int = Field(gt=0)
    sha256: str = Field(min_length=64, max_length=64)
    tg_message_id: int


class ManifestV1(BaseModel):
    manifest_version: int = Field(default=MANIFEST_VERSION)
    file_id: str
    original_filename: str
    relative_folder_path: str = "/"
    original_size_bytes: int = Field(gt=0)
    original_sha256: str = Field(min_length=64, max_length=64)
    storage_channel_id: int
    chunk_count: int = Field(gt=0)
    chunks: list[ManifestChunk]
    created_at: str


def build_manifest_v1(
    *,
    file_id: uuid.UUID,
    original_filename: str,
    relative_folder_path: str,
    original_size_bytes: int,
    original_sha256: str,
    storage_channel_id: int,
    chunks: list[ManifestChunk],
) -> ManifestV1:
    ordered = sorted(chunks, key=lambda c: c.index)
    if len(ordered) == 0:
        raise ValueError("Cannot build manifest with zero chunks")
    return ManifestV1(
        manifest_version=MANIFEST_VERSION,
        file_id=str(file_id),
        original_filename=original_filename,
        relative_folder_path=relative_folder_path or "/",
        original_size_bytes=original_size_bytes,
        original_sha256=original_sha256,
        storage_channel_id=storage_channel_id,
        chunk_count=len(ordered),
        chunks=ordered,
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def serialize_manifest(manifest: ManifestV1) -> bytes:
    return json.dumps(manifest.model_dump(), indent=2, sort_keys=True).encode("utf-8")


def parse_and_validate_manifest(raw: bytes | str) -> ManifestV1:
    data = json.loads(raw)
    manifest = ManifestV1.model_validate(data)
    if manifest.manifest_version != MANIFEST_VERSION:
        raise ValueError(f"Unsupported manifest version: {manifest.manifest_version}")
    if len(manifest.chunks) != manifest.chunk_count:
        raise ValueError("Manifest chunk_count does not match chunks array length.")
    expected_indices = list(range(manifest.chunk_count))
    actual_indices = [c.index for c in sorted(manifest.chunks, key=lambda c: c.index)]
    if actual_indices != expected_indices:
        raise ValueError("Manifest chunk indices are not contiguous starting from 0.")
    return manifest
