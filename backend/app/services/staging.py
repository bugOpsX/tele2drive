import hashlib
import os
import shutil
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

from app.core.config import get_settings


class StagingStorageError(Exception):
    """Raised when staging storage operations fail or violate safety checks."""


class StorageBackend(ABC):
    """Abstract temporary staging storage interface (local volume or S3-compatible)."""

    @abstractmethod
    def write_bytes(self, key: str, data: bytes) -> None:
        raise NotImplementedError

    @abstractmethod
    def open_stream(self, key: str, chunk_size: int = 1024 * 1024) -> Iterator[bytes]:
        raise NotImplementedError

    @abstractmethod
    def exists(self, key: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def size(self, key: str) -> int:
        raise NotImplementedError

    @abstractmethod
    def delete(self, key: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def free_bytes(self) -> int:
        raise NotImplementedError

    @abstractmethod
    def resolve_path(self, key: str) -> Path:
        raise NotImplementedError

    @abstractmethod
    async def write_async_stream(self, key: str, stream: AsyncIterator[bytes], max_bytes: int) -> int:
        raise NotImplementedError

    @abstractmethod
    def assemble_and_hash(
        self, part_keys: list[str], target_key: str, buffer_size: int = 1024 * 1024
    ) -> tuple[int, str]:
        raise NotImplementedError

    @abstractmethod
    def delete_prefix(self, prefix: str) -> int:
        raise NotImplementedError


class LocalStagingBackend(StorageBackend):
    """Local filesystem staging backend backed by a shared Docker volume."""

    def __init__(self, base_path: str | Path) -> None:
        self.base_path = Path(base_path).resolve()
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _resolve_key(self, key: str) -> Path:
        if not key or "\x00" in key or os.path.isabs(key):
            raise StagingStorageError(f"Invalid staging key: {key!r}")
        target = (self.base_path / key).resolve()
        if self.base_path not in target.parents:
            raise StagingStorageError(f"Staging key escapes base directory: {key!r}")
        return target

    def write_bytes(self, key: str, data: bytes) -> None:
        target = self._resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_suffix(target.suffix + ".tmp")
        with tmp_path.open("wb") as fh:
            fh.write(data)
        tmp_path.replace(target)

    def open_stream(self, key: str, chunk_size: int = 1024 * 1024) -> Iterator[bytes]:
        target = self._resolve_key(key)
        if not target.is_file():
            raise StagingStorageError(f"Staging object not found: {key!r}")
        with target.open("rb") as fh:
            while True:
                chunk = fh.read(chunk_size)
                if not chunk:
                    break
                yield chunk

    def exists(self, key: str) -> bool:
        return self._resolve_key(key).is_file()

    def size(self, key: str) -> int:
        target = self._resolve_key(key)
        if not target.is_file():
            raise StagingStorageError(f"Staging object not found: {key!r}")
        return target.stat().st_size

    def delete(self, key: str) -> None:
        target = self._resolve_key(key)
        if target.is_file():
            target.unlink()

    def free_bytes(self) -> int:
        return shutil.disk_usage(self.base_path).free

    def resolve_path(self, key: str) -> Path:
        return self._resolve_key(key)

    async def write_async_stream(self, key: str, stream: AsyncIterator[bytes], max_bytes: int) -> int:
        target = self._resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_suffix(target.suffix + ".tmp")
        written = 0
        try:
            with tmp_path.open("wb") as fh:
                async for chunk in stream:
                    if not chunk:
                        continue
                    written += len(chunk)
                    if written > max_bytes:
                        raise StagingStorageError("Upload part exceeds allowed maximum size.")
                    fh.write(chunk)
            tmp_path.replace(target)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise
        return written

    def assemble_and_hash(
        self, part_keys: list[str], target_key: str, buffer_size: int = 1024 * 1024
    ) -> tuple[int, str]:
        target = self._resolve_key(target_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_suffix(target.suffix + ".tmp")
        digest = hashlib.sha256()
        total = 0
        try:
            with tmp_path.open("wb") as out:
                for pkey in part_keys:
                    ppath = self._resolve_key(pkey)
                    if not ppath.is_file():
                        raise StagingStorageError(f"Missing staged part: {pkey!r}")
                    with ppath.open("rb") as inp:
                        while True:
                            buf = inp.read(buffer_size)
                            if not buf:
                                break
                            out.write(buf)
                            digest.update(buf)
                            total += len(buf)
            tmp_path.replace(target)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise
        return total, digest.hexdigest()

    def delete_prefix(self, prefix: str) -> int:
        target = self._resolve_key(prefix)
        removed = 0
        if target.is_dir():
            for path in list(target.rglob("*")):
                if path.is_file():
                    path.unlink(missing_ok=True)
                    removed += 1
            shutil.rmtree(target, ignore_errors=True)
        elif target.is_file():
            target.unlink(missing_ok=True)
            removed = 1
        return removed


def get_staging_backend() -> StorageBackend:
    settings = get_settings()
    if settings.staging_backend == "local":
        return LocalStagingBackend(settings.staging_local_path)
    raise NotImplementedError(
        "S3 staging backend will be implemented in Phase 5; use STAGING_BACKEND=local for Phase 1."
    )
