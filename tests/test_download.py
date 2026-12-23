import hashlib

import pytest

from sobrevida.data import download


def test_table_matches_readme():
    names = [f.name for f in download.FILES]
    assert sum(n.endswith(".parquet") for n in names) == 5
    assert sum(n.endswith(".pdf") for n in names) == 2
    assert not any(n.endswith(".csv") for n in names)
    assert all(len(f.sha256) == 64 for f in download.FILES)
    assert download.FILES[0].url.endswith("/2020/INFLUD20-23-03-2026.parquet")


def test_existing_file_with_right_hash_is_skipped(tmp_path, monkeypatch):
    content = b"abc"
    f = download.RemoteFile("x.bin", "", hashlib.sha256(content).hexdigest())
    (tmp_path / "x.bin").write_bytes(content)
    monkeypatch.setattr(download, "_stream", lambda *a, **k: pytest.fail("must not download"))
    assert download.ensure_files((f,), tmp_path) == {"x.bin": f.sha256}


def test_wrong_hash_raises_clear_error(tmp_path):
    f = download.RemoteFile("x.bin", "", "0" * 64)
    (tmp_path / "x.bin").write_bytes(b"abc")
    with pytest.raises(download.HashMismatchError, match="x.bin"):
        download.ensure_files((f,), tmp_path)


def test_missing_file_is_downloaded_and_verified(tmp_path, monkeypatch):
    content = b"hello"
    f = download.RemoteFile("y.bin", "", hashlib.sha256(content).hexdigest())
    monkeypatch.setattr(download, "_stream", lambda url, dest: dest.write_bytes(content))
    assert "y.bin" in download.ensure_files((f,), tmp_path)
