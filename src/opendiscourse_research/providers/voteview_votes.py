"""Voteview's individual House votes for one early Congress (HTTP only).

The Clerk's files before 2003 give last names and no member id, so these years need a source that has ids.
"""

from __future__ import annotations

import httpx

from ..ingestion.base import client as http_client
from .voteview import ORIGIN, USER_AGENT

FIRST_CONGRESS = 101
LAST_CONGRESS = 107


def votes_url(congress: int) -> str:
    """Address of one Congress's House votes; later ones are refused because the Clerk identifies members."""
    if not FIRST_CONGRESS <= congress <= LAST_CONGRESS:
        raise ValueError(f"only the {FIRST_CONGRESS}st to {LAST_CONGRESS}th Congress need Voteview's votes; the Clerk covers later ones")
    return f"{ORIGIN}/votes/H{congress}_votes.csv"


def fetch(congress: int, *, http: httpx.Client | None = None) -> tuple[bytes, str]:
    """The file and its Last-Modified; a short or missing body is an error."""
    session = http or http_client()
    try:
        response = session.get(votes_url(congress), headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}, timeout=300)
        size = response.headers.get("content-length")
        if response.status_code != 200 or not response.content or (size and int(size) != len(response.content)):
            raise RuntimeError(f"Voteview did not return the {congress}th Congress votes: HTTP {response.status_code}, {len(response.content)} of {size} bytes")
        return response.content, response.headers.get("last-modified", "")
    finally:
        if http is None:
            session.close()
