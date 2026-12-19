"""Cross-platform exclusive file lock (POSIX ``flock``, Windows ``msvcrt``)."""

from __future__ import annotations

import time
from typing import IO, Any

try:  # POSIX
    import fcntl
except ImportError:  # Windows
    fcntl = None  # type: ignore[assignment]
    import msvcrt


def lock_exclusive(handle: IO[Any]) -> None:
    """Block until this process holds an exclusive lock on the open file."""
    if fcntl is not None:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        return
    handle.seek(0)
    while True:
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return
        except OSError:
            time.sleep(0.05)


def unlock(handle: IO[Any]) -> None:
    """Release a lock taken by :func:`lock_exclusive` (closing the file also releases it)."""
    if fcntl is not None:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        return
    handle.seek(0)
    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
