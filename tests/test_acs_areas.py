"""Area tables: published numbers kept exactly, proof before commit, safe reruns, with and without compression."""

from __future__ import annotations

import os
import shutil
import zipfile
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path

import pytest
from db_cluster import cloned_database

pytest.importorskip("duckdb", reason="needs the ingest extra")

from opendiscourse_research.artifact_storage import retained_path
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.data_checks import _problems, load_checks
from opendiscourse_research.db import connect
from opendiscourse_research.files import DamagedFileError
from opendiscourse_research.ingestion import acs_areas as aa
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.models.acs_area import AREA_COLUMNS
from opendiscourse_research.repositories import compression
from opendiscourse_research.repositories.legislation import register_artifact

BASE = "https://www2.census.gov/programs-surveys/acs/summary_file/{}/table-based-SF"
PLACES = [("0100000US", "United States", "010"), ("0400000US01", "Alabama", "040"), ("1500000US010010201001", "Block Group 1", "150")]
FILES = {
    "b01001": "GEO_ID|B01001_E001|B01001_M001|B01001_E002|B01001_M002\n0100000US|331097593|-555555555|164200298|8084\n"
              "0400000US01|5028092|-555555555|2445896|1187\n1500000US010010201001|674|202||\n",
    "b19013": "GEO_ID|B19013_E001|B19013_M001\n0100000US|75149|152\n1500000US010010201001|-666666666|-222222222\n",
    "b98013": "GEO_ID|B98013_E001|B98013_E002\n0100000US|93.4|0.5\n",
}
SHELLS = (
    "\ufeffTable ID|Line|Indent|Unique ID|Label|Title|Universe|Type\n"
    "B01001|1.0|0|B01001_001|Total:|Sex by Age|Total population|int\nB01001|2.0|1|B01001_002|Male:|Sex by Age|Total population|int\n"
    "B19013|0.5|0||Median income --|Median Income|Households|int\nB19013|1.0|0|B19013_001|Median income|Median Income|Households|int\n"
    "B98013|1.0|0|B98013_001|Rate|Coverage|Total population|float\nB98013|2.0|0|B98013_002|Other|Coverage|Total population|float\n"
)


def _keep(folder: Path, name: str, url: str, year: int, window: int) -> None:
    path = folder / name
    digest = sha256(path.read_bytes()).hexdigest()
    kept = retained_path(path, digest)
    shutil.copy(path, kept)
    register_artifact(aa.SOURCES[window], url, str(kept), f"acs{window}_areas:{year}:{url.removeprefix('https://www2.census.gov')}",
                      status="downloaded", checksum_sha256=digest, bytes_downloaded=kept.stat().st_size)


def _package(folder: Path, files: dict[str, str] | None = None, shells: str = SHELLS, *, year: int = 2022, window: int = 5) -> None:
    folder.mkdir(exist_ok=True)
    base, span = BASE.format(year), f"{window}YR"
    with zipfile.ZipFile(folder / f"{span}Data.zip", "w") as out:
        for table, text in (files or FILES).items():
            out.writestr(f"acsdt{window}y{year}-{table}.dat", text)
    rows = [{**dict.fromkeys(AREA_COLUMNS, ""), "geo_id": g, "name": n, "sumlevel": s, "component": "00",
             "state": g[9:11], "county": g[11:14] if s == "150" else ""} for g, n, s in PLACES]
    (folder / f"Geos{year}{span}.txt").write_text(
        "\ufeff" + "\n".join("|".join(cells) for cells in [[c.upper() for c in AREA_COLUMNS], *([row[c] for c in AREA_COLUMNS] for row in rows)]) + "\n", encoding="utf-8", newline="\n")
    (folder / f"ACS{year}{span}_Table_Shells.txt").write_text(shells, encoding="utf-8", newline="\n")
    _keep(folder, f"{span}Data.zip", f"{base}/data/{span}Data/{span}Data.zip", year, window)
    for name in (f"Geos{year}{span}.txt", f"ACS{year}{span}_Table_Shells.txt"):
        _keep(folder, name, f"{base}/documentation/{name}", year, window)


@pytest.fixture(params=["off", "auto"])
def database(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[bool]:
    """A private database, once with ordinary tables and once compressed; yields whether it is compressed."""
    monkeypatch.setattr(settings, "free_space_floor_gb", 0)
    monkeypatch.setattr(settings, "table_compression", request.param)
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))
    monkeypatch.setattr(aa, "VALUES", compression.Layout("fact", "acs_area_value", "table_key", 2, "table_key", "area_no"))
    with cloned_database():
        with connect() as conn:
            packed = compression.available(conn)
        if request.param == "auto" and not packed:
            assert not os.environ.get("OPENDISCOURSE_REQUIRE_TIMESCALEDB"), "this server should have TimescaleDB"
            pytest.skip("this PostgreSQL server has no TimescaleDB")
        sync_inventory()
        yield packed


def _load(year: int = 2022, **options: object) -> dict[str, object]:
    connector = aa.AreaTablesConnector(year, **options)  # type: ignore[arg-type]
    run_connector(connector)
    return connector.result


def _rows(query: str) -> list[tuple[object, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(query)]


def test_header_layouts() -> None:
    paired = aa.parse_header("GEO_ID|B01001_E001|B01001_M001\n", "B01001")
    assert (paired.field_ids, paired.estimates, paired.margins, paired.names) == (["B01001_001"], [1], [2], ["geo_id", "e1", "m1"])
    assert aa.parse_header("GEO_ID|B1_M001|B1_E001", "B1").names == ["geo_id", "m1", "e1"]
    for bad in ("GEO_ID|B01001_E001|B01001_E001", "GEO_ID|B01001_E001|B01001_E002|B01001_M001", "GEO_ID|B01002_E001", "GEO|B01001_E001", "GEO_ID"):
        with pytest.raises(DamagedFileError):
            aa.parse_header(bad, "B01001")
    assert aa.table_key(2022, 17) == 202250017 and aa.VALUES.span(202250017) == (202250010, 202250020)


def test_only_covered_releases() -> None:
    with pytest.raises(ValueError, match="2021-2024"):
        aa.AreaTablesConnector(2020)
    with pytest.raises(ValueError, match="1-year releases 2021-2025"):
        aa.AreaTablesConnector(2020, window=1)
    with pytest.raises(ValueError, match="not for 3"):
        aa.AreaTablesConnector(2022, window=3)
    assert aa.table_key(2022, 17, 1) == 202210017


def _check(name: str) -> list[str]:
    check = next(c for c in load_checks() if c.id == name)
    with connect() as conn:
        return _problems(conn, check)


@pytest.mark.db
def test_one_year_and_five_year_figures_stand_side_by_side(database: bool, tmp_path: Path) -> None:
    """The same table and release in both lengths: each keeps its own numbers, source and checks."""
    states = "GEO_ID|B01003_E001|B01003_M001\n0100000US|{0}|-1\n0400000US01|{0}|-1\n"
    shell = SHELLS + "B01003|1.0|0|B01003_001|Total|Total Population|Total population|int\n"
    _package(tmp_path / "five", {**FILES, "b01003": states.format(500)}, shell)
    _package(tmp_path / "one", {**FILES, "b01003": states.format(700)}, shell, window=1)
    _load()
    result = _load(window=1)
    assert (result["window_years"], result["tables_loaded"], result["tables_listed_without_a_file"]) == (1, 4, [])
    assert _load(window=1)["tables_loaded"] == 0
    assert _rows("SELECT w, estimate FROM (VALUES (5), (1)) v (w) CROSS JOIN LATERAL fact.acs_area_numbers('B01003_001', 2022, '010', w) ORDER BY w") == [(1, 700), (5, 500)]
    assert _rows("SELECT t.window_years, a.dataset_id FROM fact.acs_area_table t JOIN ingest.artifact a ON a.artifact_id = t.source_artifact_id GROUP BY 1, 2 ORDER BY 1") == [
        (1, "census.acs_1"), (5, "census.acs_5_bulk")]
    found = _check("area-tables-add-up")  # one state holds everyone; the five-year figures lack counties, tracts and block groups
    assert [line.split(":")[0] for line in found] == ["2022, 5-year, level 050", "2022, 5-year, level 140", "2022, 5-year, level 150"]
    assert _check("area-tables-complete") == ["2022, 1-year: 4 tables held, 1422 published", "2022, 5-year: 4 tables held, 1182 published"]
    with connect() as conn:
        conn.execute("UPDATE fact.acs_area_value SET estimates = ARRAY[699] WHERE table_key / 10000 = 20221 AND area_no = 2 AND estimates = ARRAY[700::float8]")
    assert _check("area-tables-add-up")[0] == "2022, 1-year, level 040: 699 people in 1 places, 700 published for the nation"


@pytest.mark.db
def test_a_table_the_publisher_lists_without_a_file_is_named(database: bool, tmp_path: Path) -> None:
    """Six Puerto Rico tables of 2021 are described and never published; any other missing file still stops the load."""
    known = SHELLS + "".join(f"{t}|1.0|0|{t}_001|Total:|Moved|Population|int\n" for t in ("B07203PR", "B07404EPR"))
    empty = {"b07404epr": "GEO_ID|B07404EPR_E001|B07404EPR_M001\n"}  # a file without places: nothing published for this small group
    _package(tmp_path / "in", {**FILES, **empty}, known, year=2021, window=1)
    result = _load(2021, window=1)
    assert (result["tables_loaded"], result["tables_listed_without_a_file"]) == (4, ["B07203PR"])
    assert _rows("SELECT area_count FROM fact.acs_area_table WHERE table_id = 'B07404EPR'") == [(0,)]
    assert _check("area-values-match-list") == []
    _package(tmp_path / "other", shells=known + "B07204PR|1.0|0|B07204PR_001|Total:|Moved|Population|int\n", year=2021, window=1)
    with pytest.raises(DamagedFileError, match="B07204PR"):
        _load(2021, window=1)


@pytest.mark.db
def test_every_number_is_kept_as_published(database: bool, tmp_path: Path) -> None:
    _package(tmp_path / "in")
    result = _load()
    assert (result["tables_loaded"], result["rows_loaded"], result["tables_held"], result["areas"], result["compressed"]) == (3, 6, 3, 3, database)
    assert _rows("SELECT table_id, geo_id, estimates, margins FROM fact.acs_area_row ORDER BY table_key, area_no") == [
        ("B01001", "0100000US", [331097593, 164200298], [-555555555, 8084]),
        ("B01001", "0400000US01", [5028092, 2445896], [-555555555, 1187]),
        ("B01001", "1500000US010010201001", [674, None], [202, None]),
        ("B19013", "0100000US", [75149], [152]),
        ("B19013", "1500000US010010201001", [-666666666], [-222222222]),
        ("B98013", "0100000US", [93.4, 0.5], None),
    ]
    assert _rows("SELECT line::text, position, field_id FROM fact.acs_area_field JOIN fact.acs_area_table USING (table_key) WHERE table_id = 'B19013' ORDER BY line") == [
        ("0.5", None, None), ("1.0", 1, "B19013_001")]
    assert _rows("SELECT * FROM fact.acs_area_numbers('B01001_002', 2022, '040')") == [("0400000US01", "Alabama", 2445896, 1187)]
    assert _rows("SELECT table_id, title, estimates, margins FROM fact.acs_area_profile('1500000US010010201001', 2022) ORDER BY 1") == [
        ("B01001", "Sex by Age", [674, None], [202, None]), ("B19013", "Median Income", [-666666666], [-222222222])]
    if database:
        assert _rows("SELECT count(*) FROM timescaledb_information.chunks WHERE is_compressed") == [(2,)]
    with connect() as conn, pytest.raises(Exception, match="no field B01001_009"):
        conn.execute("SELECT * FROM fact.acs_area_numbers('B01001_009', 2022, '040')")


@pytest.mark.db
def test_areas_missing_from_the_place_list_are_added_once(database: bool, tmp_path: Path) -> None:
    """A known place keeps its row and name; a new one is added with its state and county codes; a held release still adds."""
    _package(tmp_path / "in")
    with connect() as conn:
        kept = conn.execute("INSERT INTO core.geography (geography_type, geoid, name, state_fips) VALUES ('state', '01', 'Alabama', '01') RETURNING geography_id").fetchone()
    assert _load()["places_added"] == {"block_group": 1}
    held = "SELECT geography_type, geoid, name, state_fips, county_fips FROM core.geography WHERE geography_type IN ('state', 'block_group') ORDER BY 1, 2"
    both = [("block_group", "010010201001", None, "01", "001"), ("state", "01", "Alabama", "01", None)]
    assert _rows(held) == both
    assert _load()["places_added"] == {}
    assert _rows("SELECT geography_id FROM core.geography WHERE geography_type = 'state'") == [(kept["geography_id"],)]
    with connect() as conn:
        conn.execute("DELETE FROM core.geography WHERE geography_type = 'block_group'")
    result = _load()
    assert (result["tables_loaded"], result["places_added"]) == (0, {"block_group": 1})
    assert _rows(held) == both


@pytest.mark.db
def test_reruns_resume_reload_and_replace(database: bool, tmp_path: Path) -> None:
    _package(tmp_path / "in")
    # Keys 1, 2 and 3 in ranges of two make two groups: 1 alone, then 2 and 3.
    assert _load(groups=1)["tables_held"] == 1
    assert _load()["tables_loaded"] == 2
    assert _load()["tables_loaded"] == 0
    before = _rows("SELECT * FROM fact.acs_area_value ORDER BY 1, 2")
    assert _load(reload=True)["tables_loaded"] == 3
    assert _rows("SELECT * FROM fact.acs_area_value ORDER BY 1, 2") == before
    _package(tmp_path / "new", {**FILES, "b19013": FILES["b19013"].replace("75149", "75150")})
    assert _load()["tables_loaded"] == 3  # a new package replaces the whole release
    assert _rows("SELECT estimate FROM fact.acs_area_numbers('B19013_001', 2022, '010')") == [(75150,)]
    assert _rows("SELECT count(*) AS n, count(DISTINCT source_artifact_id) AS files FROM fact.acs_area_table") == [(3, 1)]


@pytest.mark.db
def test_a_difference_undoes_only_its_group(database: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _package(tmp_path / "in")
    real = aa.stored_fingerprint
    monkeypatch.setattr(aa, "stored_fingerprint", lambda conn, key, header, work: (0, 0) if key % 10 == 3 else real(conn, key, header, work))
    with pytest.raises(RuntimeError, match="B98013: stored values differ"):
        _load()
    assert _rows("SELECT table_id FROM fact.acs_area_table") == [("B01001",)]
    assert _rows("SELECT DISTINCT table_key FROM fact.acs_area_value") == [(202250001,)]
    monkeypatch.setattr(aa, "stored_fingerprint", real)
    assert _load()["tables_held"] == 3


@pytest.mark.db
def test_the_proof_notices_a_changed_or_moved_number(database: bool, tmp_path: Path) -> None:
    path = tmp_path / "x.dat"
    path.write_text(FILES["b01001"], encoding="utf-8", newline="\n")
    header = aa.parse_header(path.read_text(encoding="utf-8").splitlines()[0], "B01001")
    base = aa.fingerprint(path, header, header.names, skip=1, spill=tmp_path / "s")
    for old, new in (("674|202", "202|674"), ("8084", "8085"), ("0400000US01|", "0100000US|"), ("674|202||", "674|202|0|")):
        path.write_text(FILES["b01001"].replace(old, new), encoding="utf-8", newline="\n")
        assert aa.fingerprint(path, header, header.names, skip=1, spill=tmp_path / "s") != base


@pytest.mark.db
@pytest.mark.parametrize(("table", "text", "message"), [
    ("b19013", "GEO_ID|B19013_E001|B19013_M001\n0100000US|75149|x\n", "not a number"),
    ("b19013", "GEO_ID|B19013_E001|B19013_M001\n9900000US|75149|1\n", "unlisted place"),
    ("b19013", "GEO_ID|B19013_E001|B19013_M001\n0100000US|75149\n", "wrong number of values"),
    ("b19013", "GEO_ID|B19013_E002|B19013_M002\n0100000US|1|2\n", "names other numbers"),
    ("b19013", "GEO_ID|B19013_E001|B19013_M001\n", "0 lines"),
    ("b19014", "GEO_ID|B19014_E001\n0100000US|1\n", "without a description"),
])
def test_unexpected_files_stop_the_load(database: bool, tmp_path: Path, table: str, text: str, message: str) -> None:
    _package(tmp_path / "in", {**FILES, table: text})
    with pytest.raises(Exception, match=message):
        _load()
    assert _rows("SELECT count(*) FROM fact.acs_area_value WHERE table_key <> 202250001") == [(0,)]


@pytest.mark.db
def test_missing_files_and_full_disks_are_refused(database: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(FileNotFoundError, match="download-census acs5_areas --year 2022"):
        _load()
    _package(tmp_path / "in")
    monkeypatch.setattr(settings, "free_space_floor_gb", 10**9)
    with pytest.raises(RuntimeError, match="capacity gate"):
        _load()
