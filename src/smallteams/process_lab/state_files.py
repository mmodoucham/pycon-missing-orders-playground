"""File checks for private lab state and SQLite sidecars."""

import os
from pathlib import Path
import stat

SQLITE_SUFFIXES = ("", "-journal", "-wal", "-shm")


def regular_file(path: Path) -> bool:
    """Allow missing files and require regular files for existing artifacts."""
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(mode):
        raise RuntimeError(f"Lab artifact {path} must not be a symbolic link")
    if not stat.S_ISREG(mode):
        raise RuntimeError(f"Lab artifact {path} must be a regular file")
    return True


def regular_opener(name: str, flags: int) -> int:
    """Open a lab file with no-follow protection on platforms that support it."""
    path = Path(name)
    regular_file(path)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    descriptor = os.open(path, flags, 0o600)
    if not stat.S_ISREG(os.fstat(descriptor).st_mode):
        os.close(descriptor)
        raise RuntimeError(f"Lab artifact {path} must be a regular file")
    return descriptor


def validate_sqlite_files(path: Path) -> None:
    # sqlite3 opens its own descriptors, including any journal files.
    for suffix in SQLITE_SUFFIXES:
        regular_file(path.with_name(path.name + suffix))
