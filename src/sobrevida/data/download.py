"""Download and verify the official SIVEP-Gripe Parquet files and documentation PDFs.

Only missing files are downloaded. Every file is checked against the SHA-256 listed in
data/README.md; an existing file with the right hash is skipped, a wrong hash is an error.
"""

from __future__ import annotations

import hashlib
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from sobrevida import config


@dataclass(frozen=True)
class RemoteFile:
    name: str
    subdir: str  # path under the base URL, "" for the root
    sha256: str

    @property
    def url(self) -> str:
        sub = f"{self.subdir}/" if self.subdir else ""
        return f"{config.S3_BASE}/{sub}{self.name}"


FILES: tuple[RemoteFile, ...] = (
    RemoteFile(
        "INFLUD20-23-03-2026.parquet",
        "2020",
        "371723b91c0e4de1ae4067c8a6ee04887430869fa8d3c561d4b9106fb89e0c0b",
    ),
    RemoteFile(
        "INFLUD21-23-03-2026.parquet",
        "2021",
        "ecad01062f23715551a1e5e82fa1d9b28f0ea25e2c486a49518a15bf489ee790",
    ),
    RemoteFile(
        "INFLUD22-23-03-2026.parquet",
        "2022",
        "93aab4d4ef3ad87250d0179935156329f02a3b6947341654c06c1be26e67b9f1",
    ),
    RemoteFile(
        "INFLUD23-23-03-2026.parquet",
        "2023",
        "3adfca92884f4b213caaf81b1adf83e18416b19842c273a7e20c4ba9c9440070",
    ),
    RemoteFile(
        "INFLUD24-23-03-2026.parquet",
        "2024",
        "015135a33779ce28e2a0c43a83c06b7e76c11144ec47463a54687f8ca5e23f5a",
    ),
    RemoteFile(
        "dicionario-de-dados-2019-a-2025.pdf",
        "",
        "6b92d438cf1cab28cd3719a7bcc48df3c269cf271f7c8181e334db2e849a0e35",
    ),
    RemoteFile(
        "ficha-de-notificacao-2025.pdf",
        "",
        "6b3f4a3244487ba14747a768c212b2ad9b894db339df4b62d51043f637c29789",
    ),
)


class HashMismatchError(RuntimeError):
    pass


def sha256_of(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


def parquet_path(year: int, raw_dir: Path | None = None) -> Path:
    return (raw_dir or config.DATA_RAW) / f"INFLUD{year % 100}-{config.RELEASE}.parquet"


def _check(path: Path, expected: str) -> str:
    got = sha256_of(path)
    if got != expected:
        raise HashMismatchError(
            f"SHA-256 mismatch for {path.name}: expected {expected}, got {got}. "
            "Delete the file and run again, or check data/README.md."
        )
    return got


def _stream(url: str, dest: Path, chunk: int = 1 << 20) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url) as resp, tmp.open("wb") as out:  # noqa: S310
        while block := resp.read(chunk):
            out.write(block)
    tmp.replace(dest)


def ensure_files(
    files: tuple[RemoteFile, ...] = FILES, raw_dir: Path | None = None
) -> dict[str, str]:
    """Download what is missing and verify everything. Returns name -> verified sha256."""
    raw_dir = raw_dir or config.DATA_RAW
    raw_dir.mkdir(parents=True, exist_ok=True)
    verified: dict[str, str] = {}
    for f in files:
        dest = raw_dir / f.name
        if dest.exists():
            status = "present"
        else:
            print(f"downloading {f.url}", flush=True)
            _stream(f.url, dest)
            status = "downloaded"
        verified[f.name] = _check(dest, f.sha256)
        print(f"OK ({status}) {verified[f.name]}  {f.name}", flush=True)
    return verified


def main() -> int:
    try:
        ensure_files()
    except HashMismatchError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
