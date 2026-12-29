"""The bulk files of the Bureau of Labor Statistics (download.bls.gov): list a folder, download a file.

BLS may block programs that do not say how to reach their owner, so each user sets ``BLS_CONTACT`` for their own copy.
The contact goes to this one host, over HTTPS, and nowhere else: redirects are not followed, and errors and stored records leave it out.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx

from .. import telemetry
from ..config import settings

HOST = "download.bls.gov"
ROOT = f"https://{HOST}/pub/time.series/"
PAUSE_SECONDS = 1.0


class BlsAccessError(RuntimeError):
    """BLS cannot be asked, or refused; the message says what to do."""


def _headers() -> dict[str, str]:
    contact = (settings.bls_contact or "").strip()
    if not contact:
        raise BlsAccessError(
            "BLS's bulk files need a way to reach you. Add BLS_CONTACT=your-email to .env; only BLS receives it. "
            "Without it, the data service (BLS_API_KEY) still works, within its daily limit."
        )
    if not contact.isascii() or not contact.isprintable():
        raise BlsAccessError("BLS_CONTACT in .env must be one line of plain letters, such as an email address.")
    return {"User-Agent": f"opendiscourse-research/0.1 (contact: {contact})"}


def _check(url: str) -> None:
    parts = urlparse(url)
    if parts.scheme != "https" or parts.netloc != HOST:
        raise BlsAccessError(f"not a file of {HOST}: {url}")


def _refuse(url: str, response: httpx.Response) -> None:
    if response.status_code != 200:
        advice = " BLS refused this program; do not retry in a loop." if response.status_code in (401, 403) else ""
        raise BlsAccessError(f"BLS answered HTTP {response.status_code} for {url}.{advice}")


def _client(transport: httpx.BaseTransport | None) -> httpx.Client:
    # telemetry keeps the address and the status of a call, never its headers, so the contact stays out of the logs
    return telemetry.instrument(httpx.Client(timeout=120, follow_redirects=False, headers=_headers(), transport=transport))


def read_folder(url: str = ROOT, *, transport: httpx.BaseTransport | None = None, sleep: Callable[[float], None] = time.sleep) -> str:
    """The folder page as BLS sends it."""
    _check(url)
    sleep(PAUSE_SECONDS)
    with _client(transport) as http:
        response = http.get(url)
    _refuse(url, response)
    return response.text


def download(url: str, target: Path, *, transport: httpx.BaseTransport | None = None, sleep: Callable[[float], None] = time.sleep) -> int:
    """Save one file as ``target`` and return its size; an interrupted or short download never takes that name."""
    _check(url)
    sleep(PAUSE_SECONDS)
    part = target.with_name(target.name + ".part")
    with _client(transport) as http, http.stream("GET", url, headers={"Accept-Encoding": "identity"}) as response:
        _refuse(url, response)
        with part.open("wb") as out:
            size = sum(out.write(chunk) for chunk in response.iter_bytes(1 << 20))
    expected = response.headers.get("content-length")
    if expected is not None and int(expected) != size:
        raise BlsAccessError(f"BLS announced {expected} bytes for {url} and sent {size}; start it again.")
    part.replace(target)
    return size


def file_url(folder: str, name: str) -> str:
    """The address of a file such as ``cu.data.1.AllItems`` in the folder ``cu``."""
    return urljoin(ROOT, f"{folder}/{name}")
