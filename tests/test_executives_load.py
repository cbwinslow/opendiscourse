"""Unit and database tests for the Federal Executives Connector (congress.executives, Phase 4A)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.executives import (
    EXECUTIVE_ORG_OCD,
    SOURCE_ID,
    ExecutivesConnector,
    parse_executives,
)
from opendiscourse_research.providers.congress_legislators import Commit

SAMPLE_YAML = b"""
- id:
    bioguide: T999001
    govtrack: 999001
    icpsr_prez: 99991
  name:
    first: Jane
    last: FormerRep
    official_full: Jane FormerRep
  bio:
    birthday: '1950-05-01'
    gender: F
  terms:
  - type: viceprez
    start: '2001-01-20'
    end: '2005-01-20'
    party: Democrat
  - type: prez
    start: '2005-01-20'
    end: '2009-01-20'
    party: Democrat
- id:
    govtrack: 999002
    icpsr_prez: 99992
  name:
    first: John
    last: NeverCongress
  bio:
    birthday: '1945-07-04'
    gender: M
  terms:
  - type: prez
    start: '2009-01-20'
    end: '2013-01-20'
    party: Republican
"""


class _FakeClient:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def resolve_commit(self, ref: str = "main") -> Commit:
        return Commit("a" * 40, "2026-12-16")

    def file_url(self, sha: str, name: str) -> str:
        return f"https://example.invalid/{sha}/{name}"

    def size(self, url: str, name: str) -> int:
        return len(self._payload)

    def download(self, url: str, name: str, expected: int) -> bytes:
        assert expected == len(self._payload)
        return self._payload

    def close(self) -> None:
        pass


def test_parse_executives_reads_bioguide_and_non_bioguide_entries() -> None:
    records = parse_executives(SAMPLE_YAML)
    assert len(records) == 2
    assert records[0].member_key == "T999001"
    assert [t.role for t in records[0].terms] == ["vice_president", "president"]
    assert records[1].member_key == "govtrack:999002"
    assert [t.role for t in records[1].terms] == ["president"]


def test_parse_executives_refuses_entry_without_stable_id() -> None:
    bad = b"- id: {}\n  name: {first: No, last: Id}\n  terms: []\n"
    with pytest.raises(ValueError, match="neither bioguide nor govtrack"):
        parse_executives(bad)


def test_parse_executives_drops_shared_upstream_identifier() -> None:
    shared_yaml = b"""
- id:
    bioguide: B000789
    govtrack: 401701
    icpsr_prez: 99883
  name: {first: John, last: Breckinridge}
  terms: [{type: viceprez, start: '1857-03-04', end: '1861-03-04', party: Democrat}]
- id:
    bioguide: B001005
    govtrack: 401967
    icpsr_prez: 99883
  name: {first: James, last: Buchanan}
  terms: [{type: prez, start: '1857-03-04', end: '1861-03-04', party: Democrat}]
"""
    records = parse_executives(shared_yaml)
    assert len(records) == 2
    for rec in records:
        assert ("icpsr_prez", "99883") not in rec.identifiers
        # Full unmodified upstream block is still preserved in raw safety copy.
        assert rec.raw["id"]["icpsr_prez"] == 99883
    assert ("bioguide", "B000789") in records[0].identifiers
    assert ("bioguide", "B001005") in records[1].identifiers


@pytest.fixture(scope="module")
def exec_db() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
def test_executives_connector_joins_existing_bioguide_creates_non_bioguide_and_is_idempotent(
    exec_db: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))
    # Seed an existing Congressional member with BioGuide T999001 to prove identifier-only join.
    with connect() as conn:
        existing_person = conn.execute(
            "INSERT INTO core.person (full_name) VALUES ('Jane FormerRep') RETURNING person_id"
        ).fetchone()["person_id"]
        conn.execute(
            "INSERT INTO core.person_identifier (person_id, namespace, external_id) "
            "VALUES (%s, 'bioguide', 'T999001')",
            (existing_person,),
        )
        conn.commit()

    first = ExecutivesConnector(client=_FakeClient(SAMPLE_YAML))
    run_connector(first)
    assert first.result["executives"] == 2
    assert first.result["people_matched"] == 1
    assert first.result["people_created"] == 1
    assert first.result["terms_inserted"] == 3
    assert first.result["conflicts"] == []

    # Verify existing person got both terms and safety copy was written for both executives.
    with connect() as conn:
        roles = [
            r["role"]
            for r in conn.execute(
                "SELECT m.role FROM core.membership m "
                "JOIN core.organization_identifier oi ON oi.organization_id = m.organization_id "
                "WHERE m.person_id = %s AND oi.external_id = %s ORDER BY m.start_date",
                (existing_person, EXECUTIVE_ORG_OCD),
            ).fetchall()
        ]
        safety_count = conn.execute(
            "SELECT count(*) AS n FROM core.legislator_source_record WHERE source_file = 'executive.yaml'"
        ).fetchone()["n"]
    assert roles == ["vice_president", "president"]
    assert safety_count == 2

    # Second run is 100% idempotent.
    second = ExecutivesConnector(client=_FakeClient(SAMPLE_YAML))
    run_connector(second)
    assert second.result["people_created"] == 0
    assert second.result["terms_inserted"] == 0
    assert second.result["terms_updated"] == 0
    assert SOURCE_ID == "congress.executives"
