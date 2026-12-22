"""USAspending Award Data Archive (HTTP only): complete yearly files of every federal award transaction."""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from ..ingestion.base import client as http_client
from .usaspending import BASE_URL

LIST_URL = f"{BASE_URL}/bulk_download/list_monthly_files/"
FAMILIES = ("contracts", "assistance")
FIRST_YEAR = 2007
_WAITS = (30, 120, 300)


@dataclass(frozen=True)
class ArchiveFile:
    """One published yearly file."""

    name: str
    url: str
    updated: str
    bytes: int


def find(fiscal_year: int, family: str, *, http: httpx.Client | None = None) -> ArchiveFile:
    """The current complete file for one fiscal year; delta files are ignored."""
    session = http or http_client()
    try:
        body = {"agency": "all", "fiscal_year": fiscal_year, "type": family}
        response = session.post(LIST_URL, json=body, timeout=120)
        response.raise_for_status()
        files = [f for f in response.json()["monthly_files"] if f["fiscal_year"] == fiscal_year and "_Full_" in f["file_name"]]
        if len(files) != 1:
            raise ValueError(f"USAspending lists {len(files)} complete {family} files for {fiscal_year}, expected 1")
        head = session.head(files[0]["url"], timeout=60)
        head.raise_for_status()
        return ArchiveFile(files[0]["file_name"], files[0]["url"], files[0]["updated_date"], int(head.headers["content-length"]))
    finally:
        if http is None:
            session.close()


def download(file: ArchiveFile, dest: Path, *, http: httpx.Client | None = None) -> str:
    """Stream the file to ``dest`` and return its SHA-256. The server cannot resume, so a broken transfer starts again."""
    session = http or http_client()
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        for wait in (*_WAITS, None):
            digest, size = hashlib.sha256(), 0
            try:
                with session.stream("GET", file.url, timeout=300) as response:
                    response.raise_for_status()
                    with dest.open("wb") as out:
                        for chunk in response.iter_bytes(1 << 20):
                            out.write(chunk)
                            digest.update(chunk)
                            size += len(chunk)
                if size == file.bytes:
                    return digest.hexdigest()
                problem = f"received {size} of {file.bytes} bytes"
            except httpx.HTTPError as exc:
                problem = type(exc).__name__
            if wait is None:
                dest.unlink(missing_ok=True)
                raise RuntimeError(f"{file.name}: {problem} after {len(_WAITS) + 1} tries")
            time.sleep(wait)
        raise RuntimeError("unreachable")
    finally:
        if http is None:
            session.close()
