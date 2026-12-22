"""Unit and DB tests for the portable FEC pas2 PAC-to-candidate Connector (Phase 8B)."""

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.fec_pas2 import FecPas2Connector, iter_pas2_rows_from_zip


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
