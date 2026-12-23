"""American Housing Survey: typed values kept exactly, proof before commit, safe reruns, whole years only."""

from __future__ import annotations

import shutil
import zipfile
from collections.abc import Iterator
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote

import pytest
from db_cluster import cloned_database

from opendiscourse_research.artifact_storage import retained_path
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.files import DamagedFileError, members
from opendiscourse_research.ingestion import housing_survey as hs
from opendiscourse_research.ingestion.census_files import IncompleteCoverageError
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.repositories.legislation import register_artifact

HOMES = "CONTROL,TENURE,NOTE,RENT,WEIGHT\n'001','1','a, \"b\" \\ {c}',650,1948.50\n'002',' ','\0',.,-6\n'003','NULL','',.5,1E-3\n".replace("'a, \"b\" \\ {c}'", '"\'a, ""b"" \\ {c}\'"')
PEOPLE = "control,PLINE,AGE\n'001','1',44\n'001','2',007\n"


def _zip(path: Path, **parts: str) -> Path:
    with zipfile.ZipFile(path, "w") as out:
        for name, text in parts.items():
            out.writestr(f"{name}.csv", text)
    return path


def _keep(tmp_path: Path, name: str, year: int = 1997, **parts: str) -> None:
    path = _zip(tmp_path / name, **parts)
    digest = sha256(path.read_bytes()).hexdigest()
    kept = retained_path(path, digest)
    shutil.copy(path, kept)
    url = f"https://www2.census.gov/programs-surveys/ahs/{year}/{quote(name)}"
    register_artifact(hs.PRODUCT.dataset, url, str(kept), f"test:{name}", status="downloaded", checksum_sha256=digest, bytes_downloaded=kept.stat().st_size)


def _load(year: int = 1997, **options: object) -> dict[str, object]:
    connector = hs.HousingSurveyConnector(year, download=lambda year: None, **options)  # type: ignore[arg-type]
    run_connector(connector)
    return connector.result


def test_values_are_cleaned_without_changing_what_they_say() -> None:
    assert [hs._number(v) for v in ("650", "0.50", ".5", "007", "-6", "1E-3", "-0", ".", " ")] == ["650", "0.50", "0.5", "7", "-6", "0.001", "0", None, None]
    assert [hs._code(v) for v in ("'01'", "' '", "'\0'", "''", "'X '", "")] == ["01", None, None, None, "X ", None]
    for clean, bad in ((hs._number, "abc"), (hs._number, "NaNa"), (hs._code, "17")):
        with pytest.raises(DamagedFileError):
            clean(bad)


def test_the_single_file_of_early_years_is_one_record_per_home() -> None:
    assert [hs.record_type(n) for n in ("ahs1985n.csv", "x/AHS1974M.csv", "household.csv", "person.csv")] == ["household", "household", "household", "person"]


def test_a_file_that_would_lose_values_is_refused(tmp_path: Path) -> None:
    for text, reason in (("CONTROL,A\n'1',2\n'2',3,4\n", "3 values"), ("CONTROL,A,a\n'1',2,3\n", "repeated"), ("ID\n1\n", "CONTROL"), ("CONTROL,A\n'1','2'\n'2',3\n", "line 3"), ("CONTROL,A\n'1',2\n' ',3\n", "no CONTROL")):
        (member,) = members(_zip(tmp_path / "x.zip", household=text))
        with pytest.raises(DamagedFileError, match=reason):
            list(hs.PublishedRecords(member))


def test_a_year_without_a_survey_is_refused() -> None:
    with pytest.raises(ValueError, match="2000"):
        hs.HousingSurveyConnector(2000)


@pytest.fixture
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
def test_a_year_loads_exactly_and_a_rerun_changes_nothing(database: None, tmp_path: Path) -> None:
    _keep(tmp_path, "AHS 1997 National PUF v1.0 CSV.zip", household="CONTROL,A\n'9',1\n")
    _keep(tmp_path, "AHS 1997 National PUF v2.0 CSV.zip", household=HOMES, person=PEOPLE)
    _keep(tmp_path, "AHS 1997 National PUF v2.0 Flat CSV.zip", ahs1997n="CONTROL,A\n'9',1\n")
    first = _load()
    assert (first["status"], first["national household"], first["national person"]) == ("loaded", 3, 2)
    with connect() as conn:
        rows = conn.execute("SELECT control, codes, numbers FROM fact.ahs_record WHERE record_type = 'household' ORDER BY record_number").fetchall()
        assert [r["control"] for r in rows] == ["001", "002", "003"]
        assert rows[0]["codes"] == ["001", "1", 'a, "b" \\ {c}'] and rows[1]["codes"] == ["002", None, None] and rows[2]["codes"] == ["003", "NULL", None]
        assert rows[0]["numbers"] == [Decimal("650"), Decimal("1948.50")] and rows[1]["numbers"] == [None, Decimal("-6")]
        ages = conn.execute("SELECT control, number FROM fact.ahs_values(1997, 'national', 'person', 'age') ORDER BY record_number").fetchall()
        assert [(r["control"], r["number"]) for r in ages] == [("001", 44), ("001", 7)]
        assert conn.execute("SELECT code FROM fact.ahs_values(1997, 'national', 'household', 'TENURE') WHERE record_number = 1").fetchone()["code"] == "1"
        with pytest.raises(Exception, match="no column nope"):
            conn.execute("SELECT * FROM fact.ahs_values(1997, 'national', 'person', 'nope')")
    assert _load()["status"] == "already loaded"
    assert _load(reload=True)["national household"] == 3


@pytest.mark.db
def test_a_value_that_does_not_survive_undoes_the_load(database: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _keep(tmp_path, "AHS 1997 National PUF v2.0 CSV.zip", household=HOMES)
    _load()
    monkeypatch.setattr(hs, "_STORED", hs._STORED.replace("md5(", "md5('x' || ", 1))
    with pytest.raises(RuntimeError, match="differ from the file"):
        _load(reload=True)
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM fact.ahs_record").fetchone()["n"] == 3


@pytest.mark.db
def test_a_missing_sample_is_never_loaded_as_a_whole_year(database: None, tmp_path: Path) -> None:
    _keep(tmp_path, "AHS 1995 National PUF v2.1 CSV.zip", year=1995, ahs1995n=HOMES)
    with pytest.raises(IncompleteCoverageError, match="2 samples"):
        _load(1995)
