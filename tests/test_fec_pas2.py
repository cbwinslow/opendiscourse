"""Unit and DB tests for the portable FEC pas2 PAC-to-candidate Connector (Phase 8B)."""

from __future__ import annotations

import io
import re
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.fec_pas2 import (
    FecPas2Connector,
    iter_pas2_rows_from_zip,
)


def _make_zip(member: str, content: str) -> bytes:
    buf = io.BytesIO()
    with ZipFile(buf, "w") as zf:
        zf.writestr(ZipInfo(member, date_time=(1980, 1, 1, 0, 0, 0)), content)
    return buf.getvalue()


SAMPLE_PAS2 = (
    "C00000935|N|M4|P2026|202504159000000001|24K|CCM|PELTOLA FOR CONGRESS|"
    "ANCHORAGE|AK|99501|||03152025|5000|C00811158|H2AK01158|TR001|123456||PAC CONTRIB|9001\n"
    "C00000935|N|M5|P2026|202505159000000002|24K|CCM|PELTOLA FOR CONGRESS\x00|"
    "ANCHORAGE|AK|99501|||04152025|2500|C00811158|H2AK01158|TR002|123457||PAC CONTRIB|9002\n"
)


class _FakePas2Client:
    def __init__(self, payload: bytes | None = None) -> None:
        self._payload = payload if payload is not None else _make_zip("itpas2.txt", SAMPLE_PAS2)

    def archive_url(self, cycle: int, family: str) -> str:
        return f"https://www.fec.gov/files/bulk-downloads/{cycle}/{family}{cycle % 100:02d}.zip"

    def size(self, cycle: int, family: str) -> int:
        return len(self._payload)

    def download(self, cycle: int, family: str) -> tuple[str, bytes]:
        return self.archive_url(cycle, family), self._payload

    def close(self) -> None:
        pass


def test_iter_pas2_rows_parses_and_strips_nul() -> None:
    rows = list(iter_pas2_rows_from_zip(_make_zip("itpas2.txt", SAMPLE_PAS2)))
    assert len(rows) == 2
    assert rows[0][0] == 1
    assert rows[0][1]["cmte_id"] == "C00000935"
    assert rows[0][1]["cand_id"] == "H2AK01158"
    assert rows[0][1]["transaction_amt"] == "5000"
    assert "\x00" not in rows[1][1]["name"]


def test_pas2_connector_refuses_odd_cycle() -> None:
    with pytest.raises(ValueError, match="even year"):
        FecPas2Connector(cycle=2025, client=_FakePas2Client())


def test_pas2_connector_fails_on_empty_archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))
    empty = _make_zip("itpas2.txt", "")
    connector = FecPas2Connector(cycle=2026, client=_FakePas2Client(payload=empty))
    with pytest.raises(ValueError, match="zero rows"):
        connector.extract(connector.select(connector.discover(
            __import__("opendiscourse_research.ingestion.connector", fromlist=["ConnectorContext"]).ConnectorContext(source_id="fec.campaign_finance")
        )))
        connector.validate(
            __import__("opendiscourse_research.ingestion.connector", fromlist=["ConnectorContext"]).ConnectorContext(source_id="fec.campaign_finance")
        )


@pytest.fixture(scope="module")
def pas2_db() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
def test_fec_pas2_connector_copy_and_idempotent(
    pas2_db: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))

    c1 = FecPas2Connector(cycle=2026, client=_FakePas2Client())
    run_connector(c1)
    assert c1.result["parsed"] == 2
    assert c1.result["inserted"] == 2

    with connect() as conn:
        rows = conn.execute(
            "SELECT source_ordinal, raw->>'cmte_id' AS cmte_id, raw->>'cand_id' AS cand_id, "
            "raw->>'transaction_amt' AS amt FROM stage.fec_row "
            "WHERE family = 'pas2' AND cycle = 2026 ORDER BY source_ordinal"
        ).fetchall()
        assert len(rows) == 2
        assert rows[0]["cmte_id"] == "C00000935"
        assert rows[0]["cand_id"] == "H2AK01158"
        assert rows[0]["amt"] == "5000"

    # Re-run is 100% idempotent (0 new rows inserted).
    c2 = FecPas2Connector(cycle=2026, client=_FakePas2Client())
    run_connector(c2)
    assert c2.result["parsed"] == 2
    assert c2.result["inserted"] == 0


MART_SQL = Path(__file__).parents[1] / "dbt/models/marts/mart_member_pac_transfers.sql"


def _mart_query() -> str:
    """Render the mart's SELECT without dbt: only config() and source() are used."""
    sql = re.sub(r"\{\{\s*config\(.*?\)\s*\}\}", "", MART_SQL.read_text())
    sql = re.sub(r"\{\{\s*source\('(\w+)',\s*'(\w+)'\)\s*\}\}", r"\1.\2", sql)
    assert "{{" not in sql
    return sql


def _pas2_line(tp: str, amount: str, date: str, *, memo: str = "", sub_id: int) -> str:
    return (
        f"C00000935|N|M4|P2024|2024|{tp}|CCM|NAME|CITY|AK|99501|||{date}|{amount}|"
        f"C00811158|H2AK01158|TR{sub_id}|1|{memo}||{sub_id}\n"
    )


@pytest.mark.db
def test_pac_mart_separates_spending_against_a_member(
    pas2_db: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))
    lines = [
        _pas2_line("24K", "5000", "12152023", sub_id=1),
        _pas2_line("24Z", "100", "01052024", sub_id=2),
        _pas2_line("24E", "70000", "02302024", sub_id=3),  # impossible date
        _pas2_line("24A", "900000", "10012024", sub_id=4),
        _pas2_line("24C", "300", "", sub_id=5),
        _pas2_line("24F", "20", "03012024", sub_id=6),
        _pas2_line("24N", "30", "03012024", sub_id=7),
        _pas2_line("24R", "7", "03012024", sub_id=8),
        _pas2_line("24K", "4000", "03012024", memo="X", sub_id=9),
    ]
    first = _make_zip("itpas2.txt", "".join(lines))
    amended = _make_zip("itpas2.txt", "".join([_pas2_line("24K", "6000", "12152023", sub_id=1), *lines[1:]]))

    with connect() as conn:
        person_id = conn.execute(
            "INSERT INTO core.person (full_name) VALUES ('Test Member') RETURNING person_id"
        ).fetchone()["person_id"]
        conn.execute(
            "INSERT INTO core.person_identifier (person_id, namespace, external_id) "
            "VALUES (%s, 'fec', 'H2AK01158')",
            (person_id,),
        )
        conn.commit()

    for payload, contribution in ((first, 5100), (amended, 6100)):
        run_connector(FecPas2Connector(cycle=2024, client=_FakePas2Client(payload=payload)))
        with connect() as conn:
            rows = [r for r in conn.execute(_mart_query()).fetchall() if r["cycle"] == 2024]
        # An amended archive replaces the earlier one; it must not add to it.
        assert len(rows) == 1
        row = rows[0]
        assert row["contribution_amount"] == contribution
        assert row["independent_support_amount"] == 70000
        assert row["independent_oppose_amount"] == 900000
        assert row["coordinated_party_amount"] == 300
        assert row["communication_support_amount"] == 20
        assert row["communication_oppose_amount"] == 30
        assert row["other_amount"] == 7
        assert (row["transaction_count"], row["memo_transaction_count"]) == (8, 1)
        assert row["earliest_transaction_date"] == date(2023, 12, 15)
        assert row["latest_transaction_date"] == date(2024, 10, 1)
        assert "total_amount" not in row
