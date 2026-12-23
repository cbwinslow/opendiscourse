"""Unit tests for cold-tier FEC individual contributions Parquet connector & DuckDB reader."""

from __future__ import annotations

import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from opendiscourse_research.ingestion import fec_indiv
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.web import cold_fec


def _make_indiv_zip(zip_path: Path, lines: list[str]) -> None:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(zip_path, "w") as archive:
        archive.writestr("itcont.txt", "\n".join(lines) + "\n")


def _sample_indiv_line(
    *,
    cmte_id: str = "C00213512",
    name: str = "DOE, JANE",
    state: str = "CA",
    zip_code: str = "941071234",
    employer: str = "ACME CORP",
    occupation: str = "ENGINEER",
    dt_str: str = "03152026",
    amt: str = "1000",
    memo_cd: str = "",
    sub_id: str = "4041520261234567890",
) -> str:
    fields = [
        cmte_id,
        "N",
        "Q1",
        "P2026",
        "202604159000000001",
        "15",
        "IND",
        name,
        "SAN FRANCISCO",
        state,
        zip_code,
        employer,
        occupation,
        dt_str,
        amt,
        "",
        "TRAN1",
        "1234567",
        memo_cd,
        "",
        sub_id,
    ]
    return "|".join(fields)


@pytest.mark.unit
def test_parse_fec_date_and_indiv_line() -> None:
    assert fec_indiv.parse_fec_date("03152026") == "2026-03-15"
    assert fec_indiv.parse_fec_date("99999999") is None
    assert fec_indiv.parse_fec_date("") is None

    row = fec_indiv.parse_indiv_line(
        _sample_indiv_line(memo_cd="x"),
        cycle=2026,
        artifact_id="art-1",
        source_ordinal=1,
    )
    assert row["cmte_id"] == "C00213512"
    assert row["state"] == "CA"
    assert row["zip5"] == "94107"
    assert row["transaction_dt"] == "2026-03-15"
    assert row["transaction_amt"] == 1000.0
    assert row["memo_cd"] == "X"


@pytest.mark.unit
def test_write_parquet_and_query_duckdb_excludes_memo_x(tmp_path: Path) -> None:
    pytest.importorskip("pyarrow")
    pytest.importorskip("duckdb")

    zip_path = tmp_path / "indiv26.zip"
    _make_indiv_zip(
        zip_path,
        [
            _sample_indiv_line(cmte_id="C00213512", state="CA", amt="1000", sub_id="1"),
            _sample_indiv_line(cmte_id="C00213512", state="NY", amt="500", sub_id="2"),
            # Memo row ('X') MUST be excluded from aggregate totals
            _sample_indiv_line(cmte_id="C00213512", state="CA", amt="9999", memo_cd="X", sub_id="3"),
            # Different committee MUST NOT appear in C00213512 summary
            _sample_indiv_line(cmte_id="C00999999", state="TX", amt="5000", sub_id="4"),
        ],
    )
    cold_root = tmp_path / "cold" / "fec_indiv"
    partition_dir = cold_root / "cycle=2026"
    manifest = fec_indiv.write_indiv_zip_to_parquet(
        zip_path,
        partition_dir,
        cycle=2026,
        artifact_id="art-test",
        checksum_sha256="abc123def456",
        batch_size=2,
    )
    assert manifest["raw_line_count"] == 4
    assert manifest["parquet_row_count"] == 4
    assert manifest["parquet_files"] == 2
    assert "52 U.S.C. 30111(a)(4)" in manifest["notice"]

    result = cold_fec.get_committee_individual_donors(["C00213512"], cold_root=cold_root)
    assert result["available"] is True
    assert "52 U.S.C. 30111(a)(4)" in result["notice"]
    assert result["summary"]["total_amount"] == 1500.0
    assert result["summary"]["contribution_count"] == 2
    assert result["summary"]["memo_excluded_count"] == 1
    assert result["top_states"][0]["state"] == "CA"
    assert result["top_states"][0]["total_amount"] == 1000.0


@pytest.mark.unit
def test_cold_fec_degrades_gracefully_when_missing(tmp_path: Path) -> None:
    empty_root = tmp_path / "no-parquet-here"
    res = cold_fec.get_committee_individual_donors(["C00213512"], cold_root=empty_root)
    assert res["available"] is False
    assert "52 U.S.C. 30111(a)(4)" in res["notice"]

    no_cmte = cold_fec.get_committee_individual_donors([], cold_root=empty_root)
    assert no_cmte["available"] is False


@pytest.mark.unit
def test_fec_indiv_connector_streams_and_resumes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("pyarrow")

    buf = io.BytesIO()
    with ZipFile(buf, "w") as archive:
        archive.writestr("itcont.txt", _sample_indiv_line() + "\n")
    zip_bytes = buf.getvalue()

    class _FakeFecClient:
        def __init__(self) -> None:
            self.downloads = 0

        def archive_url(self, cycle: int, family: str) -> str:
            return f"https://www.fec.gov/files/bulk-downloads/{cycle}/{family}{cycle % 100:02d}.zip"

        def size(self, cycle: int, family: str) -> int:
            return len(zip_bytes)

        def download_to_file(self, cycle: int, family: str, dest: Path) -> tuple[str, str, int]:
            self.downloads += 1
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(zip_bytes)
            import hashlib

            return self.archive_url(cycle, family), hashlib.sha256(zip_bytes).hexdigest(), len(zip_bytes)

        def close(self) -> None:
            pass

    monkeypatch.setattr(fec_indiv, "require_person_join", lambda _sid: None)
    client = _FakeFecClient()

    connector = fec_indiv.FecIndivParquetConnector(
        cycle=2026,
        client=client,  # type: ignore[arg-type]
        retain_dir=tmp_path / "fec" / "2026",
        cold_root=tmp_path / "cold" / "fec_indiv",
        reserve_bytes=0,
        register_db_artifact=False,
    )
    run_connector(connector)
    assert connector.result["status"] == "published"
    assert client.downloads == 1
    manifest_file = tmp_path / "cold" / "fec_indiv" / "cycle=2026" / "_manifest.json"
    assert json.loads(manifest_file.read_text())["parquet_row_count"] == 1

    # Second run skips existing verified partition without re-downloading
    connector2 = fec_indiv.FecIndivParquetConnector(
        cycle=2026,
        client=client,  # type: ignore[arg-type]
        retain_dir=tmp_path / "fec" / "2026",
        cold_root=tmp_path / "cold" / "fec_indiv",
        reserve_bytes=0,
        register_db_artifact=False,
    )
    run_connector(connector2)
    assert connector2.result["status"] == "skipped_existing"
    assert client.downloads == 1
