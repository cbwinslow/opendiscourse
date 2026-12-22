"""Federal court case index: case numbers, paging, completeness and refresh."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import govinfo_courts as gc
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.providers import govinfo_courts as provider


def _case(package: str, title: str = "A v. B", modified: str = "2026-01-01T00:00:00Z") -> dict[str, Any]:
    return {"packageId": package, "title": title, "dateIssued": "2025-06-13", "lastModified": modified}


@pytest.mark.parametrize(("package", "expected"), [
    ("USCOURTS-waed-2_14-cr-00134", ("waed", "district", "WA", "2:14-cr-00134", "criminal")),
    ("USCOURTS-ca9-10-16881", ("ca9", "appeals", None, "10-16881", None)),
    ("USCOURTS-caDC-04-1012", ("caDC", "appeals", None, "04-1012", None)),
    ("USCOURTS-deb-1_09-bk-11047", ("deb", "bankruptcy", "DE", "1:09-bk-11047", "bankruptcy")),
    ("USCOURTS-cit-1_12-cv-00100", ("cit", "trade", None, "1:12-cv-00100", "civil")),
])
def test_case_id_parts(package: str, expected: tuple[Any, ...]) -> None:
    case = gc.parse_case(_case(package))
    assert tuple(case[k] for k in ("court_code", "court_type", "court_state", "case_number", "case_kind")) == expected


def test_pages_are_followed_and_the_key_stays_out_of_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(provider.time, "sleep", lambda seconds: None)

    def answer(request: httpx.Request) -> httpx.Response:
        assert "secret" not in str(request.url)
        first = request.url.params["offsetMark"] == "*"
        following = "https://api.govinfo.gov/published/x?offsetMark=AoE%3D" if first else None
        return httpx.Response(200, json={"count": 2, "packages": [_case("USCOURTS-ca1-1" if first else "USCOURTS-ca1-2")], "nextPage": following})

    got = list(provider.pages(2025, "secret", http=httpx.Client(transport=httpx.MockTransport(answer))))
    assert [p["packages"][0]["packageId"] for p in got] == ["USCOURTS-ca1-1", "USCOURTS-ca1-2"]
    refused = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(403)))
    with pytest.raises(provider.CourtListError) as caught:
        list(provider.pages(2025, "secret", http=refused))
    assert "secret" not in str(caught.value)


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


def _load(tmp_path: Path, cases: list[dict[str, Any]], *, count: int | None = None, refresh: bool = False) -> dict[str, Any]:
    connector = gc.CourtCasesConnector(
        year=2025, refresh=refresh, retain_dir=tmp_path,
        pages=lambda year, key: [{"count": count if count is not None else len(cases), "packages": cases}])
    run_connector(connector)
    return connector.result


@pytest.mark.db
@pytest.mark.usefixtures("database")
def test_rerun_adds_nothing_and_refresh_updates_changed_cases(tmp_path: Path) -> None:
    cases = [_case("USCOURTS-ca9-10-1"), _case("USCOURTS-njd-2_11-cr-00546")]
    assert _load(tmp_path, cases)["inserted"] == 2
    again = _load(tmp_path, [])
    assert (again["cases"], again["inserted"], again["updated"]) == (2, 0, 0)
    changed = [_case("USCOURTS-ca9-10-1", "A v. C", "2026-02-02T00:00:00Z"), cases[1], _case("USCOURTS-ca9-10-9")]
    newer = _load(tmp_path, changed, refresh=True)
    assert (newer["inserted"], newer["updated"]) == (1, 1)
    with connect() as conn:
        row = conn.execute("SELECT title FROM core.document WHERE source_key = 'USCOURTS-ca9-10-1'").fetchone()
    assert row["title"] == "A v. C"


@pytest.mark.db
@pytest.mark.usefixtures("database")
def test_an_incomplete_listing_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="read 1 of 500"):
        _load(tmp_path / "short", [_case("USCOURTS-ca9-10-77")], count=500, refresh=True)
