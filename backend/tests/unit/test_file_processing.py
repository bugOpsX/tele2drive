import uuid
from pathlib import Path

import pytest

from app.services.file_processing import (
    IntegrityError,
    reconstruct_file,
    sha256_file,
    split_file,
)
from app.services.manifest import (
    ManifestChunk,
    build_manifest_v1,
    parse_and_validate_manifest,
    serialize_manifest,
)


def test_split_and_reconstruct_exact_binary(tmp_path: Path) -> None:
    src = tmp_path / "original.bin"
    payload = b"\x00\x01\x02TELEGRAM_DRIVE" * 20_000 + b"TAIL!"
    src.write_bytes(payload)
    orig_size, orig_sha = sha256_file(src, buffer_size=4096)

    chunks_dir = tmp_path / "chunks"
    chunks = split_file(src, chunks_dir, chunk_size_bytes=100_000, buffer_size=4096)
    assert len(chunks) > 1
    assert sum(c.size_bytes for c in chunks) == orig_size

    out = tmp_path / "reconstructed.bin"
    rec_size, rec_sha = reconstruct_file(
        [c.path for c in chunks],
        out,
        expected_chunk_sha256s=[c.sha256 for c in chunks],
        expected_total_sha256=orig_sha,
        expected_total_size=orig_size,
        buffer_size=4096,
    )
    assert rec_size == orig_size
    assert rec_sha == orig_sha
    assert out.read_bytes() == payload


def test_reconstruct_rejects_corrupted_chunk(tmp_path: Path) -> None:
    src = tmp_path / "data.bin"
    src.write_bytes(b"A" * 500 + b"B" * 500)
    _, orig_sha = sha256_file(src)
    chunks = split_file(src, tmp_path / "chunks", chunk_size_bytes=400)

    # Corrupt chunk 1 by flipping one byte
    corrupted = bytearray(chunks[1].path.read_bytes())
    corrupted[0] ^= 0xFF
    chunks[1].path.write_bytes(bytes(corrupted))

    out = tmp_path / "bad.bin"
    with pytest.raises(IntegrityError, match="Chunk 1 SHA-256 mismatch"):
        reconstruct_file(
            [c.path for c in chunks],
            out,
            expected_chunk_sha256s=[c.sha256 for c in chunks],
            expected_total_sha256=orig_sha,
        )
    assert not out.exists()


def test_manifest_v1_roundtrip_and_validation() -> None:
    fid = uuid.uuid4()
    sha = "a" * 64
    manifest = build_manifest_v1(
        file_id=fid,
        original_filename="backup.tar.zst",
        relative_folder_path="/backups",
        original_size_bytes=1024,
        original_sha256=sha,
        storage_channel_id=-1001234567890,
        chunks=[
            ManifestChunk(index=1, size_bytes=512, sha256="b" * 64, tg_message_id=102),
            ManifestChunk(index=0, size_bytes=512, sha256="c" * 64, tg_message_id=101),
        ],
    )
    raw = serialize_manifest(manifest)
    parsed = parse_and_validate_manifest(raw)
    assert parsed.file_id == str(fid)
    assert parsed.chunk_count == 2
    assert [c.index for c in parsed.chunks] == [0, 1]
    assert parsed.manifest_version == 1
