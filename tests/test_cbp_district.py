"""CBP congressional-district Connector: workbook parsing and the database contract (Story 10.8)."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from pathlib import Path

import pytest
from db_cluster import cloned_database

openpyxl = pytest.importorskip("openpyxl", reason="needs the ingest extra (CBP workbook parsing)")

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import cbp_district as cbp
from opendiscourse_research.ingestion.connector import run_connector

HEADER = [
    "State FIPS", "State", "119th Congressional District", "2017 NAICS Code", "NAICS Description",
    "Number of Establishments", "Employment", "Employment Noise Flag", "1st Quarter Payroll ($1,000)",
    "1st Quarter Payroll Noise Flag", "Annual Payroll ($1,000)", "Annual Payroll Noise Flag",
]


def _book(path: Path, rows: list[list[object]], header: list[object] | None = None) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(header or HEADER)
    for r in rows:
        ws.append(r)
    ws.append([None] * 12)
    ws.append(["Data Flags"] + [None] * 11)
    ws.append(["G", "0 to < 2% noise (low noise)"] + [None] * 10)
    wb.save(path)
    return path


GOOD = [
    ["99", "Testland", "01", "------", "Total for all sectors", 10, 100, "G", 1000, "H", 4000, "J"],
    ["99", "Testland", "01", "11----", "Agriculture", 2, 5, "G", 10, "G", 40, "G"],
    ["98", "Atlarge", "00", "------", "Total for all sectors", 1, 2, "G", 3, "G", 12, "G"],
]


def test_reads_rows_and_stops_at_footnotes(tmp_path: Path) -> None:
    congress, naics, rows = cbp.read_workbook(_book(tmp_path / "a.xlsx", GOOD))
    assert (congress, naics, len(rows)) == (119, 2017, 3)
    assert rows[0]["annual"] == 4000 and rows[0]["annual_flag"] == "J" and rows[0]["ordinal"] == 2


def test_wrong_congress_header_is_read_not_assumed(tmp_path: Path) -> None:
    header = list(HEADER)
    header[2] = "118th Congressional District"
    congress, _, _ = cbp.read_workbook(_book(tmp_path / "b.xlsx", GOOD, header))
    assert congress == 118  # the connector then refuses it against the release table


@pytest.mark.parametrize(
    ("row", "match"),
    [
        (["99", "T", "01", "------", "x", 1, 2, "X", 3, "G", 4, "G"], "noise flag"),
        (["99", "T", "01", "------", "x", "n/a", 2, "G", 3, "G", 4, "G"], "non-integer"),
        (["99", "T", "01", "------", "x", -1, 2, "G", 3, "G", 4, "G"], "non-integer or negative"),
    ],
)
def test_bad_cells_fail(tmp_path: Path, row: list[object], match: str) -> None:
    with pytest.raises(cbp.CbpError, match=match):
        cbp.read_workbook(_book(tmp_path / "c.xlsx", [row]))


def test_duplicate_rows_fail(tmp_path: Path) -> None:
    with pytest.raises(cbp.CbpError, match="duplicate"):
        cbp.read_workbook(_book(tmp_path / "d.xlsx", [GOOD[0], GOOD[0]]))


def test_header_mismatch_fails(tmp_path: Path) -> None:
    header = list(HEADER)
    header[6] = "Jobs"
    with pytest.raises(cbp.CbpError, match="column 7"):
        cbp.read_workbook(_book(tmp_path / "e.xlsx", GOOD, header))


def test_at_large_maps_to_delegate_district() -> None:
    assert cbp.district_geoid("11", "00", {"1198"}) == "1198"
    assert cbp.district_geoid("02", "00", {"0200", "0298"}) == "0200"
    with pytest.raises(cbp.CbpError):
        cbp.district_geoid("99", "07", {"9901"})


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.fixture
def _clean(database: None) -> Iterator[None]:
    yield
    with connect() as conn:
        conn.execute("DELETE FROM fact.cbp_district_estimate")
        conn.execute("DELETE FROM core.geography_boundary WHERE geography_id IN (SELECT geography_id FROM core.geography WHERE geoid IN ('9901','9800'))")
        conn.execute("DELETE FROM core.geography WHERE geoid IN ('9901','9800')")
        conn.execute("DELETE FROM ingest.artifact WHERE dataset_id = 'census.cbp_district'")
        conn.commit()


def _seed(vintage: int = 2024) -> None:
    with connect() as conn:
        art = conn.execute(
            "INSERT INTO ingest.artifact (dataset_id, remote_url, local_path, artifact_key, status) "
            "VALUES ('census.cbp_district', 'x', 'virtual://seed', 'seed', 'downloaded') RETURNING artifact_id"
        ).fetchone()
        for geoid in ("9901", "9800"):
            g = conn.execute("INSERT INTO core.geography (geography_type, geoid) VALUES ('congressional_district', %s) RETURNING geography_id", (geoid,)).fetchone()
            conn.execute(
                "INSERT INTO core.geography_boundary (geography_id, boundary_vintage, geom, source_artifact_id) "
                "VALUES (%s, %s, ST_GeomFromText('POLYGON((0 0,1 0,1 1,0 0))', 4326), %s)",
                (g["geography_id"], vintage, art["artifact_id"]),
            )
        conn.commit()


def _fake_download(path: Path):
    payload = path.read_bytes()

    def download(url: str, dest: Path) -> tuple[int, str]:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)
        return len(payload), hashlib.sha256(payload).hexdigest()

    return download


@pytest.mark.db
@pytest.mark.usefixtures("_clean")
def test_loads_with_provenance_and_is_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed()
    book = _book(tmp_path / "src.xlsx", GOOD)
    monkeypatch.setattr(cbp.provider, "download", _fake_download(book))
    first = cbp.CbpDistrictConnector(retain_dir=tmp_path / "keep")
    run_connector(first)
    assert (first.result["parsed"], first.result["inserted"]) == (3, 3)
    second = cbp.CbpDistrictConnector(retain_dir=tmp_path / "keep")
    run_connector(second)
    assert (second.result["inserted"], second.result["existing"]) == (0, 3)
    with connect() as conn:
        row = conn.execute(
            "SELECT e.* FROM fact.cbp_district_estimate e JOIN core.geography g USING (geography_id) "
            "WHERE g.geoid = '9901' AND e.naics_code = '------'"
        ).fetchone()
        at_large = conn.execute(
            "SELECT count(*) AS n FROM fact.cbp_district_estimate e JOIN core.geography g USING (geography_id) WHERE g.geoid = '9800'"
        ).fetchone()["n"]
    assert (row["establishments"], row["employment"], row["annual_payroll_thousands"]) == (10, 100, 4000)
    assert (row["employment_noise_flag"], row["q1_payroll_noise_flag"], row["annual_payroll_noise_flag"]) == ("G", "H", "J")
    assert row["congress"] == 119 and row["naics_vintage"] == 2017 and row["source_ordinal"] == 2
    assert at_large == 1


@pytest.mark.db
@pytest.mark.usefixtures("_clean")
def test_district_without_boundary_fails_and_loads_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed(vintage=2023)
    book = _book(tmp_path / "src.xlsx", GOOD)
    monkeypatch.setattr(cbp.provider, "download", _fake_download(book))
    with pytest.raises(cbp.CbpError, match="no congressional-district geography"):
        run_connector(cbp.CbpDistrictConnector(retain_dir=tmp_path / "keep"))
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM fact.cbp_district_estimate").fetchone()["n"] == 0


def test_unapproved_year_is_refused() -> None:
    with pytest.raises(ValueError, match="not approved"):
        cbp.CbpDistrictConnector(reference_year=2017)
