"""Unit and DB tests for the portable FEC Candidate Summary Connector (Phase 5A)."""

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
from opendiscourse_research.ingestion.fec_summary import (
    FecSummaryConnector,
    default_families_for_cycle,
    inner_member_name,
    parse_fec_summary_row,
    parse_fec_zip_bytes,
)


def _make_zip(member: str, content: str) -> bytes:
    buf = io.BytesIO()
    with ZipFile(buf, "w") as zf:
        # Fixed timestamp: writestr(name) stamps the clock, so two builds a second apart
        # would differ in bytes and the idempotency check would see a new artifact.
        zf.writestr(ZipInfo(member, date_time=(1980, 1, 1, 0, 0, 0)), content)
    return buf.getvalue()


SAMPLE_CN = "H2AK01158|PELTOLA, MARY|DEM|2024|AK|H|00|I|C|C00811158|PO BOX 1||ANCHORAGE|AK|99501\n"
SAMPLE_CM = "C00811158|MARY PELTOLA FOR ALASKA|TREASURER|PO BOX 1||ANCHORAGE|AK|99501|P|H|DEM|Q|||H2AK01158\n"
SAMPLE_CCL = "H2AK01158|2024|2024|C00811158|H|P|123456\n"
SAMPLE_WEBL = (
    "H2AK01158|PELTOLA, MARY|I|1|DEM|13443537.46|951851.88|14050828.27|0|691260.3|"
    "83969.49|0|0|0|0|0|0|10800004.13|AK|00||||||1615986.3|9969.28|12/31/2024|161309.36|5625\n"
)


class _FakeFecClient:
    def __init__(self) -> None:
        self._zips = {
            "cn": _make_zip("cn.txt", SAMPLE_CN),
            "cm": _make_zip("cm.txt", SAMPLE_CM),
            "ccl": _make_zip("ccl.txt", SAMPLE_CCL),
            "webl": _make_zip("webl24.txt", SAMPLE_WEBL),
        }

    def archive_url(self, cycle: int, family: str) -> str:
        return f"https://www.fec.gov/files/bulk-downloads/{cycle}/{family}{cycle % 100:02d}.zip"

    def size(self, cycle: int, family: str) -> int:
        return len(self._zips[family])

    def download(self, cycle: int, family: str) -> tuple[str, bytes]:
        return self.archive_url(cycle, family), self._zips[family]

    def close(self) -> None:
        pass


def test_inner_member_name() -> None:
    assert inner_member_name("cn", 2024) == "cn.txt"
    assert inner_member_name("webl", 2024) == "webl24.txt"


def test_parse_fec_summary_row_validates_width() -> None:
    parsed = parse_fec_summary_row("webl", SAMPLE_WEBL.strip().split("|"))
    assert parsed["cand_id"] == "H2AK01158"
    assert parsed["ttl_receipts"] == "13443537.46"
    assert parsed["other_pol_cmte_contrib"] == "1615986.3"
    with pytest.raises(ValueError, match="expected 30"):
        parse_fec_summary_row("webl", ["only", "two"])


def test_parse_fec_zip_bytes() -> None:
    rows = parse_fec_zip_bytes("ccl", 2024, _make_zip("ccl.txt", SAMPLE_CCL))
    assert len(rows) == 1
    assert rows[0]["cmte_id"] == "C00811158"


def test_parse_fec_zip_bytes_strips_nul_bytes_for_postgres_jsonb() -> None:
    nul_cm = SAMPLE_CM.replace("ALASKA", "ALASKA\x00")
    rows = parse_fec_zip_bytes("cm", 1994, _make_zip("cm.txt", nul_cm))
    assert len(rows) == 1
    assert "\x00" not in rows[0]["cmte_nm"]
    assert rows[0]["cmte_nm"] == "MARY PELTOLA FOR ALASKA"


def test_connector_refuses_odd_cycle() -> None:
    with pytest.raises(ValueError, match="even year"):
        FecSummaryConnector(cycle=2025)


def test_default_families_for_cycle_omits_ccl_before_2000() -> None:
    assert default_families_for_cycle(1998) == ("cn", "cm", "webl")
    assert default_families_for_cycle(2000) == ("cn", "cm", "ccl", "webl")
    assert FecSummaryConnector(cycle=1980, client=_FakeFecClient()).families == ("cn", "cm", "webl")
    assert FecSummaryConnector(cycle=2000, client=_FakeFecClient()).families == (
        "cn",
        "cm",
        "ccl",
        "webl",
    )


@pytest.fixture(scope="module")
def fec_db() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
def test_fec_summary_connector_end_to_end_and_idempotent(
    fec_db: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))

    c1 = FecSummaryConnector(cycle=2024, client=_FakeFecClient())
    run_connector(c1)
    assert c1.result["total_parsed"] == 4
    assert c1.result["total_inserted"] == 4
    assert set(c1.result["families"].keys()) == {"cn", "cm", "ccl", "webl"}

    with connect() as conn:
        rows = conn.execute(
            "SELECT family, raw->>'cand_id' AS cand_id, raw->>'ttl_receipts' AS receipts "
            "FROM stage.fec_row WHERE cycle = 2024 ORDER BY family"
        ).fetchall()
        assert len(rows) == 4
        by_fam = {r["family"]: r for r in rows}
        assert by_fam["webl"]["cand_id"] == "H2AK01158"
        assert by_fam["webl"]["receipts"] == "13443537.46"

    # Second run is 100% idempotent (0 new rows inserted).
    c2 = FecSummaryConnector(cycle=2024, client=_FakeFecClient())
    run_connector(c2)
    assert c2.result["total_inserted"] == 0
