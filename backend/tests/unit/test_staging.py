from pathlib import Path

import pytest

from app.services.staging import LocalStagingBackend, StagingStorageError


def test_local_staging_roundtrip(tmp_path: Path) -> None:
    backend = LocalStagingBackend(tmp_path)
    key = "uploads/test-session/part-0"
    payload = b"telegram-drive-stream-test"

    assert not backend.exists(key)
    backend.write_bytes(key, payload)
    assert backend.exists(key)
    assert backend.size(key) == len(payload)
    assert b"".join(backend.open_stream(key, chunk_size=8)) == payload
    assert backend.free_bytes() > 0

    backend.delete(key)
    assert not backend.exists(key)


@pytest.mark.parametrize("bad_key", ["", "../escape", "/etc/passwd", "a/../../b", "foo\x00bar"])
def test_local_staging_rejects_path_traversal(tmp_path: Path, bad_key: str) -> None:
    backend = LocalStagingBackend(tmp_path)
    with pytest.raises(StagingStorageError):
        backend.write_bytes(bad_key, b"x")
