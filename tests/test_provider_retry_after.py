"""Offline tests verifying HTTP 429 Retry-After handling across providers."""

from __future__ import annotations

from unittest.mock import patch

import httpx

from opendiscourse_research.providers import (
    census_acs,
    govinfo_collection,
    govinfo_courts,
    govinfo_hearings,
    govinfo_record,
)


def _mock_429_then_200(body: bytes, *, retry_after: str = "7") -> tuple[httpx.Client, list[int]]:
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        if calls[0] == 1:
            return httpx.Response(429, headers={"Retry-After": retry_after}, content=b"rate limited")
        return httpx.Response(200, content=body)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def test_govinfo_collection_honors_retry_after() -> None:
    http, calls = _mock_429_then_200(b"<urlset/>", retry_after="4")
    client = govinfo_collection.GovInfoCollectionClient(
        "CRPT", client=http, pace_seconds=0.1, retries=2
    )
    with patch.object(govinfo_collection.time, "sleep") as sleep:
        assert client._get("https://www.govinfo.gov/sitemap/CRPT_2025_sitemap.xml") == b"<urlset/>"
    assert calls[0] == 2
    sleep.assert_called_once_with(4.0)


def test_govinfo_hearings_honors_retry_after() -> None:
    http, calls = _mock_429_then_200(b"<mods/>", retry_after="6")
    client = govinfo_hearings.GovInfoHearingsClient(client=http, pace_seconds=0.1, retries=2)
    with patch.object(govinfo_collection.time, "sleep") as sleep:
        assert client._get("https://www.govinfo.gov/metadata/pkg/CHRG-1/mods.xml") == b"<mods/>"
    assert calls[0] == 2
    sleep.assert_called_once_with(6.0)


def test_govinfo_record_honors_retry_after() -> None:
    http, calls = _mock_429_then_200(b"<urlset/>", retry_after="3")
    client = govinfo_record.GovInfoRecordClient(client=http, pace_seconds=0.1, retries=2)
    with patch.object(govinfo_record.time, "sleep") as sleep:
        assert client._get("https://www.govinfo.gov/sitemap/CREC_2025_sitemap.xml") == b"<urlset/>"
    assert calls[0] == 2
    sleep.assert_called_once_with(3.0)


def test_govinfo_courts_honors_retry_after() -> None:
    http, calls = _mock_429_then_200(b'{"packages":[],"count":0}', retry_after="9")
    with patch.object(govinfo_courts.time, "sleep") as sleep:
        page = govinfo_courts._page(http, 2025, "*", "fake-key")
    assert page == {"packages": [], "count": 0}
    assert calls[0] == 2
    sleep.assert_called_once_with(9.0)


def test_census_acs_honors_retry_after() -> None:
    http, calls = _mock_429_then_200(b'[["NAME"]]', retry_after="5")
    client = census_acs.AcsClient("fake-key", http=http, wait=0.1)
    with patch.object(census_acs.time, "sleep") as sleep:
        data = client.groups(2024)
    assert data == b'[["NAME"]]'
    assert calls[0] == 2
    sleep.assert_called_once_with(5.0)
