"""Read delegate archive files stored plain or zstd-compressed."""

from __future__ import annotations

from contextlib import contextmanager
import errno
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess

try:
    from compression import zstd as _zstd
except ImportError:
    _zstd = None


def _compressed(path: Path) -> Path:
    return path.with_name(path.name + ".zst")


def _decompress(path: Path) -> bytes:
    if _zstd is not None:
        return _zstd.decompress(path.read_bytes())
    if not path.exists():
        raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(path))
    tool = shutil.which("zstd")
    if tool is None:
        raise RuntimeError(
            "zstd is required to read compressed delegate archive files "
            f"(missing executable for {path})"
        )
    result = subprocess.run([tool, "-dc", str(path)], capture_output=True)
    if result.returncode:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(f"zstd -dc failed for {path}: {detail}")
    return result.stdout


def read_bytes(path) -> bytes:
    path = Path(path)
    compressed = _compressed(path)
    # The launcher may swap one form for the other between attempts, so try the plain file twice.
    for attempt in (path, compressed, path):
        try:
            return _decompress(attempt) if attempt is compressed else attempt.read_bytes()
        except FileNotFoundError:
            continue
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(path))


def digest(path) -> str:
    """SHA-256 of the uncompressed bytes, matching digests recorded before compression."""
    return hashlib.sha256(read_bytes(path)).hexdigest()


def exists(path) -> bool:
    path = Path(path)
    return path.exists() or _compressed(path).exists()


@contextmanager
def open_text(path):
    stream = io.StringIO(read_bytes(path).decode("utf-8"))
    try:
        yield stream
    finally:
        stream.close()
