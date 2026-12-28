"""HTTP-only client for the U.S. Senate Electronic Financial Disclosure portal.

Adapted from the MIT-licensed ``DMulajkar/Quantgress`` (``scrape_senate.py``) pure-HTTP
approach: accepts the eFD prohibition agreement via CSRF-protected POST, detects session
expiry bounces (``?next=...`` or ``prohibition_agreement`` in body), and paginates
``/search/report/data/`` for Periodic Transaction Reports (``report_types=[11]``).
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterator
from html.parser import HTMLParser
from typing import Any

import httpx

from ..telemetry import instrument

ROOT_URL = "https://efdsearch.senate.gov"
LANDING_URL = f"{ROOT_URL}/search/home/"
SEARCH_URL = f"{ROOT_URL}/search/"
REPORTS_URL = f"{ROOT_URL}/search/report/data/"
DEFAULT_USER_AGENT = "opendiscourse-research/0.1 (public-policy research warehouse)"

_REPORT_ID_RE = re.compile(r"/search/view/(ptr|paper)/([0-9a-fA-F-]+)/?")


class _CsrfParser(HTMLParser):
    """Extract ``csrfmiddlewaretoken`` input value using stdlib HTMLParser."""

    def __init__(self) -> None:
        super().__init__()
        self.token: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "input" or self.token is not None:
            return
        attr_map = dict(attrs)
        if attr_map.get("name") == "csrfmiddlewaretoken" and attr_map.get("value"):
            self.token = attr_map["value"]


class _LinkParser(HTMLParser):
    """Extract ``href`` and visible anchor text from an eFD table cell."""

    def __init__(self) -> None:
        super().__init__()
        self.href: str | None = None
        self._in_a = False
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a" and self.href is None:
            attr_map = dict(attrs)
            self.href = attr_map.get("href")
            self._in_a = True

    def handle_data(self, data: str) -> None:
        if self._in_a:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_a:
            self._in_a = False

    @property
    def text(self) -> str:
        return " ".join("".join(self._parts).split())


def parse_report_link(html_cell: str) -> tuple[str, str, str, str]:
    """Return ``(report_kind, report_id, href, title)`` from an eFD DataTables HTML cell."""
    parser = _LinkParser()
    parser.feed(html_cell)
    href = (parser.href or "").strip()
    match = _REPORT_ID_RE.search(href)
    if not match:
        raise ValueError(f"unexpected Senate eFD report link: {href!r}")
    kind = "electronic" if match.group(1) == "ptr" else "paper"
    return kind, match.group(2).lower(), href, parser.text


def is_bounced(response: httpx.Response) -> bool:
    """True when eFD redirected or rendered the prohibition agreement gate."""
    return str(response.url).startswith(LANDING_URL) or "prohibition_agreement" in response.text


class SenateEfdClient:
    """Thin stateful HTTP adapter for ``efdsearch.senate.gov``."""

    def __init__(
        self,
        *,
        timeout: float = 45.0,
        rate_limit_seconds: float = 1.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.rate_limit_seconds = rate_limit_seconds
        self._owns_client = client is None
        self._client = client or instrument(httpx.Client(
            timeout=timeout,
            headers={"User-Agent": DEFAULT_USER_AGENT},
            follow_redirects=True,
        ))
        self._csrf: str | None = None

    def handshake(self) -> None:
        """Accept the eFD prohibition agreement and capture the session CSRF token."""
        landing = self._client.get(LANDING_URL)
        landing.raise_for_status()
        parser = _CsrfParser()
        parser.feed(landing.text)
        if not parser.token:
            raise RuntimeError("Senate eFD landing page did not contain csrfmiddlewaretoken")
        agreed = self._client.post(
            LANDING_URL,
            data={"csrfmiddlewaretoken": parser.token, "prohibition_agreement": "1"},
            headers={"Referer": LANDING_URL},
        )
        agreed.raise_for_status()
        csrf = self._client.cookies.get("csrftoken") or self._client.cookies.get("csrf")
        if not csrf:
            raise RuntimeError("Senate eFD did not issue a CSRF cookie after accepting the agreement")
        self._csrf = csrf

    def _ensure_session(self) -> None:
        if not self._csrf:
            self.handshake()

    def iter_ptrs(
        self,
        *,
        start_date: str = "01/01/2012 00:00:00",
        end_date: str = "",
        batch_size: int = 100,
    ) -> Iterator[dict[str, Any]]:
        """Yield listing metadata for every PTR in the given date window."""
        self._ensure_session()
        offset = 0
        while True:
            if self.rate_limit_seconds > 0:
                time.sleep(self.rate_limit_seconds)
            payload: dict[str, Any] | None = None
            for attempt in (1, 2):
                resp = self._client.post(
                    REPORTS_URL,
                    data={
                        "start": str(offset),
                        "length": str(batch_size),
                        "report_types": "[11]",  # 11 = Periodic Transaction Report
                        "filer_types": "[]",
                        "submitted_start_date": start_date,
                        "submitted_end_date": end_date,
                        "candidate_state": "",
                        "senator_state": "",
                        "office_id": "",
                        "first_name": "",
                        "last_name": "",
                        "csrfmiddlewaretoken": self._csrf or "",
                    },
                    headers={"Referer": SEARCH_URL},
                )
                if resp.status_code == 200 and not is_bounced(resp):
                    try:
                        payload = resp.json()
                        break
                    except ValueError:
                        pass
                if attempt == 2:
                    raise RuntimeError(
                        f"Senate eFD report listing failed at offset {offset} (HTTP {resp.status_code})"
                    )
                self.handshake()
            assert payload is not None
            rows = payload.get("data") or []
            if not rows:
                return
            for row in rows:
                if len(row) < 5:
                    raise ValueError(f"Senate eFD listing row had {len(row)} columns, expected 5: {row!r}")
                first_name, last_name, office, report_html, filed_text = row[:5]
                report_kind, report_id, href, title = parse_report_link(str(report_html))
                yield {
                    "report_id": report_id,
                    "report_kind": report_kind,
                    "report_url": f"{ROOT_URL}{href}" if href.startswith("/") else href,
                    "report_title": title,
                    "first_name": str(first_name).strip(),
                    "last_name": str(last_name).strip(),
                    "office": str(office).strip(),
                    "filed_on_text": str(filed_text).strip(),
                    "is_amendment": "amendment" in title.lower(),
                }
            offset += len(rows)
            total = payload.get("recordsTotal")
            if isinstance(total, int) and offset >= total:
                return

    def fetch_ptr_html(self, url: str) -> bytes | None:
        """Fetch one electronic PTR HTML page, refreshing the session once on bounce."""
        self._ensure_session()
        if self.rate_limit_seconds > 0:
            time.sleep(self.rate_limit_seconds)
        resp = self._client.get(url)
        if is_bounced(resp):
            self.handshake()
            resp = self._client.get(url)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        if is_bounced(resp):
            raise RuntimeError(f"Senate eFD kept bouncing {url} back to the agreement page")
        return resp.content

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
