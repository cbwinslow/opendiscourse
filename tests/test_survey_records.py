"""Census survey records: which files, typed values kept exactly, proof before commit, safe reruns."""

from __future__ import annotations

import csv
import io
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
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import survey_records as sr
from opendiscourse_research.ingestion.bulk import ArtifactSpec
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.repositories.legislation import register_artifact

HOMES = [
    ["H", "0000001", "00100", "01", "0120", "02", "000060000", "0053", "-004"],
    ["H", "0000002", "00200", "02", "0030", "01", "-00001200", "0007", "0000"],
    ["H", "0000003", "00200", "02", "0000", "00", "         ", "    ", "0001"],
]
HOME_COLUMNS = ["RT", "SERIALNO", "PUMA", "ST", "WGTP", "NP", "HINCP", "ELEP", "wgtp1"]
PEOPLE = [["P", "0000001", "01", "01", "0100", "44", "1", "0008"], ["P", "0000001", "02", "01", "0020", "07", "2", "    "], ["P", "0000002", "01", "02", "0031", "90", "2", "0123"]]
PERSON_COLUMNS = ["RT", "SERIALNO", "SPORDER", "ST", "PWGTP", "AGEP", "SEX", "OCCP"]


def _csv(header: list[str], rows: list[list[str]]) -> str:
    text = io.StringIO()
    csv.writer(text).writerows([header, *rows])
    return text.getvalue()


def _zip(path: Path, parts: dict[str, str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as out:
        for name, text in parts.items():
            out.writestr(name, text)
        out.writestr("README.pdf", "not data")
    return path


def test_each_year_uses_files_that_hold_every_record_once() -> None:
    assert [f.url.rsplit("/", 1)[1] for f in sr.source_files(2004)] == ["csv_hus.zip", "csv_pus.zip"]
    assert [f.url.rsplit("/", 1)[1] for f in sr.source_files(2005)] == ["csv_hus.zip", "csv_pus.zip", "csv_hpr.zip", "csv_ppr.zip"]
    assert "/2007/1-Year/" in sr.source_files(2007)[0].url and "/1-Year/" not in sr.source_files(2006)[0].url
    odd = sr.source_files(2020)
    assert [(f.weight_basis, f.serial_prefix) for f in odd] == [("one_year_experimental", "")] * 2 + [("five_year", "2020")] * 2
    assert sr.control_url(2020) is None and (sr.control_url(2024) or "").endswith("pums_estimates_24.csv")
    with pytest.raises(ValueError, match="2000-2024"):
        sr.source_files(1999)


def test_an_unknown_column_stops_the_load() -> None:
    assert sr.table_columns(["RT", "PORDER", "serialno"], "person") == ["rt", "sporder", "serialno"]
    with pytest.raises(ValueError, match="newthing"):
        sr.table_columns(["SERIALNO", "NEWTHING"], "housing")
    with pytest.raises(ValueError, match="repeats"):
        sr.table_columns(["SERIALNO", "RT", "rt"], "housing")


def test_control_totals_read_both_number_styles(tmp_path: Path) -> None:
    path = tmp_path / "t.csv"
    path.write_text('st,state,characteristic,e,s,m\n0,United States,Total population,"311,591,919",173,284\n01,Alabama,"Owner (TEN in 1,2)",5,,\n')
    assert list(sr.control_totals(path)) == [
        ("00", "Total population", "United States", 311591919, 173, 284), ("01", "Owner (TEN in 1,2)", "Alabama", 5, None, None)]


def test_a_swapped_or_changed_value_changes_the_fingerprint(tmp_path: Path) -> None:
    def read(rows: list[list[str]], names: list[str]) -> dict[str, tuple[int, int]]:
        path = tmp_path / "x.csv"
        path.write_text(_csv(names, rows))
        return sr.fingerprint(path, [n.lower() for n in names], "housing", header=True, spill=tmp_path / "s").sums()

    names = ["SERIALNO", "PUMA", "HINCP"]
    base = read([["1", "00100", "0050"], ["2", "00200", "-010"]], names)
    assert read([["2", "00200", "-10"], ["1", "00100", "50"]], names) == base  # order and number padding do not matter
    assert read([["1", "00200", "50"], ["2", "00100", "-10"]], names)["puma"] != base["puma"]  # values on the wrong record
    assert read([["1", "100", "50"], ["2", "00200", "-10"]], names)["puma"] != base["puma"]  # a code lost its zeros


def test_shorthand_is_written_out_in_number_columns_only(tmp_path: Path) -> None:
    path = tmp_path / "x.csv"
    path.write_text('SERIALNO,NAICSP,INSP\n1,"01E4",01E4\n2,33E1, 900\n')
    counted = [0]
    lines = b"".join(sr._lines(path, b"a,", 0, b"", counted, frozenset({2}))).decode().splitlines()
    assert lines == ["a,1,01E4,10000", "a,2,33E1, 900"] and counted == [2]


@pytest.mark.parametrize("size", [None, 10**15])
def test_unknown_or_too_large_downloads_are_refused(monkeypatch: pytest.MonkeyPatch, size: int | None) -> None:
    monkeypatch.setattr(sr, "current_artifacts", lambda dataset: {})
    fetched: list[str] = []
    connector = sr.SurveyRecordsConnector(2005, size=lambda url: size, fetch=lambda spec, **_: fetched.append(spec.url))  # type: ignore[arg-type,return-value]
    with pytest.raises(RuntimeError, match="capacity gate"):
        run_connector(connector)
    assert fetched == []


@pytest.fixture
def database(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(settings, "free_space_floor_gb", 0)
    with cloned_database():
        sync_inventory()
        yield


def _register(tmp_path: Path, *, control_population: int = 120) -> None:
    blobs = {
        "csv_hus.zip": {"ss05husa.csv": _csv(HOME_COLUMNS, HOMES[:1]), "ss05husb.csv": _csv(HOME_COLUMNS, HOMES[1:])},
        "csv_pus.zip": {"ss05pus.csv": _csv(PERSON_COLUMNS, PEOPLE)},
        "csv_hpr.zip": {"ss05hpr.csv": _csv(HOME_COLUMNS, [["H", "0000009", "00100", "72", "0005", "00", "", "", ""]])},
        "csv_ppr.zip": {"ss05ppr.csv": _csv(PERSON_COLUMNS, [["P", "0000009", "01", "72", "0006", "03", "1", ""]])},
    }
    control = tmp_path / "pums_estimates_05.csv"
    control.write_text(
        "st,state,characteristic,e,s,m\n00,United States,Total population,151,0,0\n"
        f"01,Alabama,Total population,{control_population},0,0\n02,Alaska,Age 85 and over,31,0,0\n72,Puerto Rico,Total housing units (TYPE=1),5,0,0\n")
    paths = {url: _zip(tmp_path / name, blobs[name]) for f in sr.source_files(2005) for url in [f.url] for name in [url.rsplit("/", 1)[1]]}
    paths[str(sr.control_url(2005))] = control
    for url, path in paths.items():
        _keep(url, path)


def _keep(url: str, path: Path) -> None:
    digest = sha256(path.read_bytes()).hexdigest()
    kept = retained_path(path, digest)
    shutil.copy(path, kept)
    register_artifact(sr.SOURCE_ID, url, str(kept), f"test:{path.name}", status="downloaded", checksum_sha256=digest, bytes_downloaded=kept.stat().st_size)


def _load(year: int = 2005, **options: bool) -> dict[str, object]:
    connector = sr.SurveyRecordsConnector(year, **options)
    run_connector(connector)
    return connector.result


@pytest.mark.db
def test_a_year_loads_exactly_and_a_rerun_changes_nothing(database: None, tmp_path: Path) -> None:
    _register(tmp_path)
    result = _load()
    assert (result["housing"], result["person"], result["published_totals_compared"], result["totals_that_differ"]) == (4, 4, 4, [])
    with connect() as conn:
        home = conn.execute("SELECT * FROM fact.acs_pums_housing WHERE serialno = '0000002'").fetchone()
        assert (home["puma"], home["wgtp"], home["hincp"], home["elep"], home["valp"]) == ("00200", 30, -1200, 7, None)
        empty = conn.execute("SELECT hincp, elep, wgtp1 FROM fact.acs_pums_housing WHERE serialno = '0000003'").fetchone()
        assert (empty["hincp"], empty["elep"], empty["wgtp1"]) == (None, None, 1)
        assert conn.execute("SELECT occp FROM fact.acs_pums_person WHERE serialno = '0000001' AND sporder = 1").fetchone()["occp"] == "0008"
        column = conn.execute("SELECT * FROM fact.acs_pums_column WHERE source_member = 'ss05husb.csv' AND column_name = 'hincp'").fetchone()
        assert (column["filled_count"], column["space_blank_count"], column["zero_padded"], column["max_width"]) == (1, 1, True, 9)
        assert conn.execute("SELECT sum(record_count) AS n FROM fact.acs_pums_file").fetchone()["n"] == 8
    assert _load()["status"] == "already loaded"
    assert _load(reload=True)["person"] == 4


@pytest.mark.db
def test_a_total_that_differs_is_reported(database: None, tmp_path: Path) -> None:
    _register(tmp_path, control_population=121)
    assert _load()["totals_that_differ"] == [{"state_fips": "01", "characteristic": "Total population", "published": 121, "held": 120}]


@pytest.mark.db
def test_people_without_a_state_are_counted_in_the_state_of_their_home(database: None, tmp_path: Path) -> None:
    """Person files carry no state before 2005; their totals must still be compared."""
    people = _csv([c for c in PERSON_COLUMNS if c != "ST"], [[*row[:3], *row[4:]] for row in PEOPLE])
    control = tmp_path / "pums_estimates_03.csv"
    control.write_text("st,state,characteristic,e\n00,United States,Total population,151\n01,Alabama,Total males (SEX=1),100\n02,Alaska,Total housing units (TYPE=1),30\n")
    homes, persons = (f.url for f in sr.source_files(2003))
    _keep(homes, _zip(tmp_path / "csv_hus.zip", {"ss03hus.csv": _csv(HOME_COLUMNS, HOMES)}))
    _keep(persons, _zip(tmp_path / "csv_pus.zip", {"ss03pus.csv": people}))
    _keep(str(sr.control_url(2003)), control)
    result = _load(2003)
    assert (result["published_totals_compared"], result["totals_that_differ"]) == (3, [])


@pytest.mark.db
def test_a_value_that_does_not_survive_undoes_the_load(database: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _register(tmp_path)
    _load()
    honest = sr._lines

    def corrupt(*args: object) -> Iterator[bytes]:
        for block in honest(*args):  # type: ignore[arg-type]
            yield block.replace(b"00200", b"00201")

    monkeypatch.setattr(sr, "_lines", corrupt)
    with pytest.raises(RuntimeError, match="puma"):
        _load(reload=True)
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM fact.acs_pums_housing WHERE puma = '00200'").fetchone()["n"] == 2
        assert conn.execute("SELECT status FROM ingest.run ORDER BY started_at DESC LIMIT 1").fetchone()["status"] == "failed"


@pytest.mark.db
def test_missing_files_are_fetched_from_the_publisher(database: None, tmp_path: Path) -> None:
    asked: list[str] = []

    def fetch(spec: ArtifactSpec, **_: object) -> Path:
        asked.append(spec.url)
        raise OSError("offline")

    with pytest.raises(OSError, match="offline"):
        run_connector(sr.SurveyRecordsConnector(2005, fetch=fetch, size=lambda url: 1))
    assert asked == [sr.source_files(2005)[0].url]
