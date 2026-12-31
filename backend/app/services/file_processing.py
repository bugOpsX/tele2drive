import hashlib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_BUFFER_BYTES = 1024 * 1024  # 1 MiB bounded streaming buffer


class IntegrityError(Exception):
    """Raised when chunk or reconstructed file size/SHA-256 verification fails."""


@dataclass(frozen=True)
class ChunkSpec:
    index: int
    path: Path
    size_bytes: int
    sha256: str


def sha256_file(path: Path, buffer_size: int = DEFAULT_BUFFER_BYTES) -> tuple[int, str]:
    """Compute file byte size and SHA-256 digest using bounded-memory streaming I/O."""
    digest = hashlib.sha256()
    total = 0
    with path.open("rb") as fh:
        while True:
            buf = fh.read(buffer_size)
            if not buf:
                break
            digest.update(buf)
            total += len(buf)
    return total, digest.hexdigest()


def split_file(
    source_path: Path,
    out_dir: Path,
    chunk_size_bytes: int,
    buffer_size: int = DEFAULT_BUFFER_BYTES,
) -> list[ChunkSpec]:
    """Split source_path into independently uploadable chunks preserving exact binary content."""
    if chunk_size_bytes <= 0:
        raise ValueError("chunk_size_bytes must be positive")
    out_dir.mkdir(parents=True, exist_ok=True)

    chunks: list[ChunkSpec] = []
    index = 0
    with source_path.open("rb") as src:
        while True:
            chunk_path = out_dir / f"chunk-{index:05d}.part"
            tmp_path = chunk_path.with_suffix(".part.tmp")
            written = 0
            digest = hashlib.sha256()

            with tmp_path.open("wb") as out:
                while written < chunk_size_bytes:
                    to_read = min(buffer_size, chunk_size_bytes - written)
                    buf = src.read(to_read)
                    if not buf:
                        break
                    out.write(buf)
                    digest.update(buf)
                    written += len(buf)

            if written == 0:
                tmp_path.unlink(missing_ok=True)
                break

            tmp_path.replace(chunk_path)
            chunks.append(
                ChunkSpec(
                    index=index,
                    path=chunk_path,
                    size_bytes=written,
                    sha256=digest.hexdigest(),
                )
            )
            index += 1

    return chunks


def reconstruct_file(
    chunk_paths: list[Path],
    target_path: Path,
    *,
    expected_chunk_sha256s: list[str] | None = None,
    expected_total_sha256: str | None = None,
    expected_total_size: int | None = None,
    buffer_size: int = DEFAULT_BUFFER_BYTES,
) -> tuple[int, str]:
    """Stream-reconstruct original binary file from ordered chunks, verifying SHA-256 hashes."""
    if expected_chunk_sha256s is not None and len(expected_chunk_sha256s) != len(chunk_paths):
        raise IntegrityError("Chunk count does not match expected checksum list length.")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(target_path.suffix + ".tmp")
    total_digest = hashlib.sha256()
    total_size = 0

    try:
        with tmp_path.open("wb") as out:
            for idx, cpath in enumerate(chunk_paths):
                if not cpath.is_file():
                    raise IntegrityError(f"Missing chunk file at index {idx}: {cpath.name}")
                chunk_digest = hashlib.sha256()
                with cpath.open("rb") as inp:
                    while True:
                        buf = inp.read(buffer_size)
                        if not buf:
                            break
                        out.write(buf)
                        chunk_digest.update(buf)
                        total_digest.update(buf)
                        total_size += len(buf)

                if expected_chunk_sha256s is not None:
                    actual_chunk_sha = chunk_digest.hexdigest()
                    if actual_chunk_sha != expected_chunk_sha256s[idx]:
                        raise IntegrityError(
                            f"Chunk {idx} SHA-256 mismatch (expected {expected_chunk_sha256s[idx]}, got {actual_chunk_sha})."
                        )

        final_sha = total_digest.hexdigest()
        if expected_total_size is not None and total_size != expected_total_size:
            raise IntegrityError(
                f"Reconstructed size mismatch (expected {expected_total_size}, got {total_size})."
            )
        if expected_total_sha256 is not None and final_sha != expected_total_sha256:
            raise IntegrityError(
                f"Reconstructed file SHA-256 mismatch (expected {expected_total_sha256}, got {final_sha})."
            )

        tmp_path.replace(target_path)
        return total_size, final_sha
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
