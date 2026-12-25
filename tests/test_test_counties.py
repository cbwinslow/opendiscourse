"""Census survey test counties, 1996-1998: exact lines, right survey year, one copy, safe reruns."""

from __future__ import annotations

import shutil
import zipfile
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path

import pytest
import yaml
from db_cluster import cloned_database

from opendiscourse_research.artifact_storage import retained_path
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.files import DamagedFileError
from opendiscourse_research.ingestion import test_counties as tc
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.models.test_counties import layout
from opendiscourse_research.repositories.legislation import register_artifact

FACTOR = {year: factor for factor, year in tc.YEAR_OF_FACTOR.items()}
CHECKS = Path(__file__).parents[1] / "inventory/checks.yaml"
FIPS = {"FL": "12", "NE": "31", "NY": "36", "OH": "39", "OR": "41", "SC": "45", "TX": "48"}


def _line(record_type: str, **values: str) -> str:
    return tc._LETTER[record_type] + "".join(values.get(name, "").rjust(width) for name, _, width, _ in layout(record_type))


def _place(year: int, state: str, *, persons: str = "02") -> tuple[list[str], list[str]]:
    common = {"state": FIPS[state], "puma": "00001", "adjust98": FACTOR[year]}
    homes = [
        _line("housing", serialno="0000007", houswgt="0020", persons=persons, rhhinc="-009999", units="02", **common),
        _line("housing", serialno="0000009", houswgt="0000", **common),
    ]
    return homes, [_line("person", serialno="0000007", age=age, pwgt="0021", income2="-00450", race="01") for age in ("44", "00")]


def _archive(path: Path, **places: tuple[list[str], list[str]]) -> Path:
    with zipfile.ZipFile(path, "w") as out:
        for place, (homes, people) in places.items():
            out.writestr(f"{path.stem}/{place}HOUS.DAT", "\n".join(homes) + "\n")
            out.writestr(f"{path.stem}/{place}POP.DAT", "\r\n".join(people) + "\r\n")
    return path


def test_the_layout_covers_the_published_record_length_without_gaps() -> None:
    for record_type, width in (("housing", 198), ("person", 219)):
        fields = layout(record_type)
        assert fields[-1][1] + fields[-1][2] - 1 == width
        names = [name for name, *_ in fields if name != "filler"]  # two reserved blank fields
        assert len(set(names)) == len(names)


def test_a_line_of_another_length_is_refused(tmp_path: Path) -> None:
    homes, people = _place(1996, "FL")
    with pytest.raises(DamagedFileError, match="line 2"):
        tc.read_archive(_archive(tmp_path / "a.zip", FL=(homes, [people[0], people[1][:-1]])))


def test_an_unknown_adjustment_factor_is_refused(tmp_path: Path) -> None:
    homes, people = _place(1996, "FL")
    with pytest.raises(DamagedFileError, match="no single known year"):
        tc.read_archive(_archive(tmp_path / "a.zip", FL=([h.replace("1016363", "1016364") for h in homes], people)))


def test_another_years_file_is_dropped_only_when_it_repeats_that_year(tmp_path: Path) -> None:
    mixed = tc.read_archive(_archive(tmp_path / "ny.zip", NY=_place(1996, "NY"), NE=_place(1997, "NE")))
    own = tc.read_archive(_archive(tmp_path / "ne.zip", NE=_place(1997, "NE")))
    chosen, repeats = tc.choose({(1996, "NY"): mixed, (1997, "NE"): own})
    assert [(f.year, f.state) for f in chosen.values()] == [(1996, "36"), (1997, "31")] and repeats == ["1996 NY archive repeats 1997 state 31"]
    other = tc.read_archive(_archive(tmp_path / "x.zip", NE=_place(1997, "NE", persons="03")))
    with pytest.raises(DamagedFileError, match="differs from that year's own"):
        tc.choose({(1996, "NY"): mixed, (1997, "NE"): other})


@pytest.fixture
def database(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(settings, "free_space_floor_gb", 0)
    with cloned_database():
        sync_inventory()
        yield


def _keep(path: Path, url: str) -> None:
    digest = sha256(path.read_bytes()).hexdigest()
    kept = retained_path(path, digest)
    shutil.copy(path, kept)
    register_artifact(tc.SOURCE_ID, url, str(kept), f"test:{url}", status="downloaded", checksum_sha256=digest, bytes_downloaded=kept.stat().st_size)


def _keep_all(tmp_path: Path, **florida: str) -> None:
    for year, states in tc.STATES.items():
        for state in states:
            places = {state: _place(year, state, **(florida if (year, state) == (1996, "FL") else {}))}
            if (year, state) == (1996, "NY"):
                places["NE"] = _place(1997, "NE")
            _keep(_archive(tmp_path / f"Pums{year % 100}{state}.zip", **places), tc.archive_url(year, state))
    dictionary = tmp_path / "dictionary.pdf"
    dictionary.write_bytes(b"%PDF-1.4 test")
    _keep(dictionary, tc.DICTIONARY_URL)


def _load(**options: bool) -> dict[str, object]:
    def no_download(*args: object, **kwargs: object) -> Path:
        raise AssertionError("everything is already kept")

    connector = tc.TestCountiesConnector(fetch=no_download, **options)
    run_connector(connector)
    return connector.result


@pytest.mark.db
def test_all_years_load_exactly_and_a_rerun_changes_nothing(database: None, tmp_path: Path) -> None:
    _keep_all(tmp_path)
    first = _load()
    assert (first["status"], first["files"], first["housing"], first["person"]) == ("loaded", 16, 32, 32)
    assert first["repeats_left_out"] == ["1996 NY archive repeats 1997 state 31"]
    with connect() as conn:
        home = conn.execute("SELECT serialno, houswgt, rhhinc, units, rooms FROM fact.acs_test_county_housing WHERE survey_year = 1996 AND state = '12' ORDER BY 1").fetchone()
        assert dict(home) == {"serialno": "0000007", "houswgt": 20, "rhhinc": -9999, "units": "02", "rooms": None}
        assert [r["age"] for r in conn.execute("SELECT age FROM fact.acs_test_county_person WHERE survey_year = 1998 AND state = '45' ORDER BY record_number")] == [44, 0]
        assert conn.execute("SELECT count(*) AS n FROM fact.acs_test_county_housing WHERE state = '31' AND survey_year = 1996").fetchone()["n"] == 0
        check = next(c["sql"] for c in yaml.safe_load(CHECKS.read_text())["checks"] if c["id"] == "survey-test-counties-complete")
        assert conn.execute(check).fetchall() == []
        conn.execute("DELETE FROM fact.acs_test_county_person WHERE survey_year = 1996 AND state = '12' AND record_number = 2")
        conn.execute("DELETE FROM fact.acs_test_county_housing WHERE survey_year = 1998 AND state = '45'")
        assert [tuple(r.values()) for r in conn.execute(check)] == [("1996 state 12", "1 people held, 2 stated by their homes"), ("1998 state 45", "not loaded")]
        conn.rollback()
    assert _load()["status"] == "already loaded"
    assert _load(reload=True)["person"] == 32


@pytest.mark.db
def test_a_line_that_does_not_survive_undoes_the_load(database: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _keep_all(tmp_path)
    _load()
    rebuilt = tc._rebuilt
    monkeypatch.setattr(tc, "_rebuilt", lambda kind: rebuilt("housing") if kind == "housing" else rebuilt(kind) + tc.sql.SQL(" || 'x'"))
    with pytest.raises(RuntimeError, match="differ from the file"):
        _load(reload=True)
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM fact.acs_test_county_person").fetchone()["n"] == 32


@pytest.mark.db
def test_homes_that_state_another_number_of_people_stop_the_load(database: None, tmp_path: Path) -> None:
    _keep_all(tmp_path, persons="03")
    with pytest.raises(RuntimeError, match="another number of people"):
        _load()
