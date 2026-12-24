"""Unit and DB tests for the NYC City Council open-data pilot Connector (Phase 4B)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import ConnectorContext, run_connector
from opendiscourse_research.ingestion.local_nyc_council import (
    NYC_JURISDICTION_CODE,
    NYC_JURISDICTION_OCD,
    NycCouncilConnector,
    parse_nyc_file_number,
    parse_nyc_legislation,
)

SAMPLE_ROWS = [
    {
        "matter_id": "74798",
        "status": "Committee",
        "file_num": "Int 1202-2025",
        "law_number": "NA",
        "primary_sponsor": "Marte",
        "committee": "Committee on Parks and Recreation",
        "name": "Prohibiting the installation of artificial grass in city parks.",
        "intro_date": "2025-02-27T00:00:00.000",
        "agenda_date": "2025-02-27T00:00:00.000",
        "previous_file_number": "NA",
        "modified_date": "2025-03-06T14:27:56.000",
        "title": "A Local Law to amend the administrative code of the city of New York, in relation to artificial grass",
        "summary": "Prohibits installing artificial grass in city parks.",
    },
    {
        "matter_id": "72001",
        "status": "Enacted",
        "file_num": "Int 0010-2024",
        "law_number": "2024/042",
        "primary_sponsor": "Adams",
        "committee": "Committee on Housing and Buildings",
        "name": "Housing transparency.",
        "intro_date": "2024-01-18T00:00:00.000",
        "modified_date": "2024-05-01T10:00:00.000",
        "title": "A Local Law in relation to housing transparency",
        "summary": "Requires annual public housing reports.",
    },
]
SAMPLE_BYTES = json.dumps(SAMPLE_ROWS).encode("utf-8")


class _FakeNycClient:
    def __init__(self, payload: bytes, published: int = 2) -> None:
        self._payload = payload
        self.published = published

    def build_url(self, *, limit: int = 200, offset: int = 0) -> str:
        return f"https://data.cityofnewyork.us/resource/6ctv-n46c.json?$limit={limit}&$offset={offset}"

    def estimate_bytes(self, limit: int) -> int:
        return max(1, limit) * 2048

    def fetch_legislation_json(self, *, limit: int = 200, offset: int = 0) -> tuple[str, bytes]:
        return self.build_url(limit=limit, offset=offset), self._payload

    def count(self) -> int:
        return self.published

    def close(self) -> None:
        pass


@pytest.mark.parametrize(
    ("file_num", "matter_id", "expected"),
    [
        ("Int 1202-2025", "74798", ("int", "1202-2025")),
        ("Res 0045-2024", "71000", ("res", "0045-2024")),
        (None, "99999", ("matter", "99999")),
    ],
)
def test_parse_nyc_file_number(
    file_num: str | None, matter_id: str, expected: tuple[str, str]
) -> None:
    assert parse_nyc_file_number(file_num, matter_id) == expected


def test_parse_nyc_legislation_preserves_all_fields() -> None:
    records = parse_nyc_legislation(SAMPLE_BYTES)
    assert len(records) == 2
    assert records[0].bill_type == "int"
    assert records[0].bill_number == "1202-2025"
    assert records[0].legislative_session == "2025"
    assert records[0].law_number is None  # 'NA' cleaned to None
    assert records[1].law_number == "2024/042"
    assert records[1].raw["summary"] == "Requires annual public housing reports."


def test_connector_refuses_invalid_bounds() -> None:
    with pytest.raises(ValueError, match="limit must be between"):
        NycCouncilConnector(limit=0)
    with pytest.raises(ValueError, match="limit must be between"):
        NycCouncilConnector(limit=50_001)


def _checked(payload: bytes, published: int, **options: int) -> None:
    connector = NycCouncilConnector(client=_FakeNycClient(payload, published), **options)  # type: ignore[arg-type]
    context = connector.extract(ConnectorContext(source_id="local.nyc_council"))
    connector.validate(connector.stage(context))


def test_a_full_load_must_hold_every_published_bill() -> None:
    _checked(SAMPLE_BYTES, 2)
    with pytest.raises(ValueError, match="2 of the 3 bills"):
        _checked(SAMPLE_BYTES, 3)
    _checked(SAMPLE_BYTES, 3, limit=2)


def test_bills_that_would_overwrite_each_other_are_refused() -> None:
    twice = json.dumps([SAMPLE_ROWS[0], {**SAMPLE_ROWS[0], "matter_id": "1"}]).encode()
    with pytest.raises(ValueError, match="share a year and file number"):
        _checked(twice, 2)


@pytest.fixture(scope="module")
def nyc_db() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
def test_nyc_council_connector_end_to_end_and_idempotent(
    nyc_db: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))

    c1 = NycCouncilConnector(limit=2, client=_FakeNycClient(SAMPLE_BYTES))
    run_connector(c1)
    assert c1.result["bills_inserted"] == 2
    assert c1.result["bills_updated"] == 0
    assert c1.result["enacted_local_laws"] == 1
    assert c1.result["sessions"] == 2

    with connect() as conn:
        jur = conn.execute(
            "SELECT name, classification FROM core.jurisdiction WHERE jurisdiction_id = %s",
            (NYC_JURISDICTION_OCD,),
        ).fetchone()
        assert jur == {"name": "New York City", "classification": "municipality"}
        bills = conn.execute(
            "SELECT bill_type, bill_number, metadata->>'law_number' AS law_number, "
            "metadata->>'summary' AS summary, metadata->>'primary_sponsor' AS sponsor "
            "FROM core.bill WHERE jurisdiction = %s ORDER BY bill_number",
            (NYC_JURISDICTION_CODE,),
        ).fetchall()
        assert len(bills) == 2
        assert bills[0]["law_number"] == "2024/042"
        assert bills[0]["sponsor"] == "Adams"
        assert bills[1]["summary"] == "Prohibits installing artificial grass in city parks."

    # Rerun is idempotent (0 new inserts, 2 updates).
    c2 = NycCouncilConnector(limit=2, client=_FakeNycClient(SAMPLE_BYTES))
    run_connector(c2)
    assert c2.result["bills_inserted"] == 0
    assert c2.result["bills_updated"] == 2
