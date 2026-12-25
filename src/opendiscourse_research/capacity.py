"""Conservative preflight checks for all bulk acquisition workflows."""

from __future__ import annotations

import re
import shutil
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from time import monotonic, sleep

import httpx

from .config import settings

MiB = 1024 * 1024
GiB = 1024 * MiB
#: Large loads leave this much free, or this share of a smaller disk, unless FREE_SPACE_FLOOR_GB says otherwise.
FLOOR_BYTES, FLOOR_SHARE = 300 * GiB, 0.15
#: No load of any size starts below this, or below this share of a smaller disk: a full disk stops PostgreSQL.
MINIMUM_BYTES, MINIMUM_SHARE = 20 * GiB, 0.02

# A HEAD request only needs response headers, never a body -- it should be
# fast even for a large file. Discovered live: some Census artifacts (large
# ACS Detailed Table files) took 35s+ just for HEAD response headers,
# repeatedly, so probing with the same 45s timeout used for real downloads
# (ingestion/base.py::client()) meant one slow URL could cost up to ~90s
# (attempt + retry) before falling back to "unknown". A dedicated, much
# shorter timeout here fails fast into that same retry/unknown-size path
# instead.
_PROBE_TIMEOUT = 10.0

# A bulk plan preview calls remote_size() once per artifact -- hundreds of
# times for a multi-table ACS plan. Discovered live: unpaced back-to-back
# HEAD requests to the same publisher (Census) produced a high rate of
# timeouts, each costing a 45s wait plus a retry, turning a preview that
# should take minutes into the better part of an hour. Same fix as FRED's
# providers/fred.py::PACE_SECONDS.
PACE_SECONDS = 0.5
_last_probe = 0.0


@dataclass(frozen=True)
class RemoteObject:
    url: str
    bytes: int | None
    source: str = "remote"


def _probe_client() -> httpx.Client:
    return httpx.Client(
        timeout=_PROBE_TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": "research-db/0.1"},
    )


def _probe_size(url: str) -> RemoteObject:
    with _probe_client() as http:
        response = http.head(url)
        if response.is_success and response.headers.get("content-length"):
            return RemoteObject(url, int(response.headers["content-length"]), "head")
        # Stream and close immediately: never turn a size probe into a full
        # download when a publisher ignores the Range header.
        with http.stream("GET", url, headers={"Range": "bytes=0-0"}) as response:
            response.raise_for_status()
            match = re.search(r"/(\d+)$", response.headers.get("content-range", ""))
            if match:
                return RemoteObject(url, int(match.group(1)), "range")
            if response.headers.get("content-length"):
                return RemoteObject(url, int(response.headers["content-length"]), "get")
            max_probe_bytes = 25 * 1024 * 1024
            total = 0
            for chunk in response.iter_bytes(chunk_size=65536):
                total += len(chunk)
                if total > max_probe_bytes:
                    return RemoteObject(url, None, "unknown")
            if total > 0:
                return RemoteObject(url, total, "stream")
    return RemoteObject(url, None, "unknown")


def remote_size(url: str) -> RemoteObject:
    """Obtain a published byte size without downloading the object.

    A one-byte range request is a safe fallback for publishers that do not
    implement HEAD. An unavailable size remains unknown and deliberately
    prevents automatic approval -- including when the probe itself fails
    (timeout, connection reset): one retry after a short pause absorbs a
    transient blip, but a persistent failure must not abort a preview
    covering many other artifacts. A bulk plan with hundreds of artifacts
    makes a network hiccup on any single one a near-certainty, not an edge
    case.
    """
    global _last_probe
    for attempt in range(2):
        wait = PACE_SECONDS - (monotonic() - _last_probe)
        if wait > 0:
            sleep(wait)
        try:
            result = _probe_size(url)
        except httpx.HTTPError:
            _last_probe = monotonic()
            if attempt == 0:
                sleep(2)
            continue
        _last_probe = monotonic()
        return result
    return RemoteObject(url, None, "error")


def _data_disk() -> tuple[int, int]:
    """Total and free bytes of the disk that holds DATA_ROOT, whether or not the folder exists yet."""
    root = Path(settings.data_root).expanduser()
    while not root.exists():
        root = root.parent
    usage = shutil.disk_usage(root)
    return usage.total, usage.free


def free_space_floor() -> int:
    """Bytes a large load must leave free on the disk of DATA_ROOT: FREE_SPACE_FLOOR_GB, else 300 GB or 15% of the disk if that is less."""
    if settings.free_space_floor_gb is not None:
        return int(settings.free_space_floor_gb * GiB)
    return min(FLOOR_BYTES, int(_data_disk()[0] * FLOOR_SHARE))


def require_working_space() -> None:
    """Stop any load, however small, before the disk of DATA_ROOT runs full. A database on another disk is not seen here."""
    total, free = _data_disk()
    needed = min(MINIMUM_BYTES, int(total * MINIMUM_SHARE))
    if free < needed:
        raise RuntimeError(
            f"only {free / GiB:.1f} GB is free on the disk of {settings.data_root}, and every load needs at least {needed / GiB:.1f} GB: "
            "free some space or move DATA_ROOT, then run the same command again"
        )


def storage_preview(
    objects: Iterable[RemoteObject],
    *,
    raw_path: Path | None = None,
    stage_multiplier: float = 1.0,
    database_multiplier: float = 1.5,
    reserve_bytes: int | None = None,
) -> dict:
    """Calculate peak space demand on the raw/database filesystem.

    The conservative default reserves one raw copy, one temporary stage copy,
    and 1.5x the raw size for PostgreSQL indexes and normalized records. A
    source contract can set more precise multipliers after a measured pilot.
    Without ``reserve_bytes`` the free-space floor stays free (``free_space_floor``).
    """
    items = list(objects)
    reserve_bytes = free_space_floor() if reserve_bytes is None else reserve_bytes
    unknown = [item.url for item in items if item.bytes is None]
    download_bytes = sum(item.bytes or 0 for item in items)
    stage_bytes = int(download_bytes * stage_multiplier)
    database_bytes = int(download_bytes * database_multiplier)
    required_bytes = download_bytes + stage_bytes + database_bytes + reserve_bytes
    target = (raw_path or Path(settings.data_root)).resolve()
    target.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(target)
    free_after = disk.free - required_bytes
    return {
        "path": str(target),
        "filesystem_free_bytes": disk.free,
        "filesystem_total_bytes": disk.total,
        "download_bytes": download_bytes,
        "stage_bytes": stage_bytes,
        "database_bytes": database_bytes,
        "reserve_bytes": reserve_bytes,
        "peak_required_bytes": required_bytes,
        "free_after_bytes": free_after,
        "unknown_urls": unknown,
        "approved": not unknown and free_after >= 0,
        "reason": "sizes unavailable"
        if unknown
        else "enough capacity"
        if free_after >= 0
        else f"insufficient capacity: up to {(required_bytes - reserve_bytes) / GiB:.1f} GB is needed and {reserve_bytes / GiB:.0f} GB must stay free, but {disk.free / GiB:.0f} GB is free",
        "objects": [asdict(item) for item in items],
    }
