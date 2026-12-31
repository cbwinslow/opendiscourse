"""The detailed race, ethnicity and tribe counts of the 2020 census: small files in the publisher's layout."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4
from zipfile import ZipFile

import pytest

pytest.importorskip("openpyxl", reason="needs the ingest extra")
import openpyxl
from db_cluster import cloned_database

from opendiscourse_research import data_checks
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.files import DamagedFileError, Member, checksum
from opendiscourse_research.ingestion import national_statistics as ns
from opendiscourse_research.ingestion import population_groups as pg
from opendiscourse_research.ingestion.census_files import products
from opendiscourse_research.ingestion.connector import run_connector

LIST = "2020-census-hispanic-origin-and-race-iterations-list.xlsx"
SPLIT = {"T03002": ["Family households", "Nonfamily households"], "T03003": list("abcdef"), "T03004": list("abcdefgh"), "T04002": list("abc")}


def age_label(first: int, last: int) -> str:
    return f"Under {last + 1} years" if first == 0 else f"{first} years and over" if last == pg.OLDEST else f"{first} years" if first == last else f"{first} to {last} years"


def labels(table: str) -> list[str]:
    if table not in pg.AGES:
        return ["!!Total:", *(f"!!Total:!!{part}" for part in SPLIT.get(table, []))]
    found = []
    for sex, first, last in pg._age_lines(table):
        name = {"": "", "1": "!!Male:", "2": "!!Female:"}[sex]
        found.append(f"!!Total:{name}" + (f"!!{age_label(int(first), int(last))}" if first.isdecimal() else ""))
    return found


def variables(letter: str, **changed: str) -> bytes:
    tables = [table for table in pg.TABLE_LINES if (table < "T03") == (letter == "a")]
    items = {f"{table}_{line:03d}N ": {"label": changed.get(f"{table}_{line}", label), "concept": "SOMETHING"}
             for table in tables for line, label in enumerate(labels(table), start=1)}
    return json.dumps({"variables": {"NAME": {"label": "Area"}, **items}}).encode()


def group_list(*extra: tuple[Any, ...]) -> bytes:
    book = openpyxl.Workbook()
    for row in [("Iteration Number", "Hispanic Origin", "Hispanic Origin Codes"), (None, "Hispanic or Latino (of any race)", "2000:2999"),
                (4016, "Central American*", "2100:2199"), (4999, "Garifuna1", "2510"), ("Iteration Number", "Race Group", "Race Codes"),
                (None, "White alone", "1000:1999"), (1024, "English alone ", "1120:1124"), (None, "1 A note.", None), *extra]:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def counts(table: str, *extra: list[Any], group: str = "1024", geoid: str = "0400000US72", withheld: bool = False) -> bytes:
    """Every line of ``table`` for one group in one area, each class holding two."""
    out = io.StringIO()
    keys = ["AGE_START", "AGE_END", "SEX"] if table in pg.AGES else [] if table == "T01001" else ["LINENO"]
    write = csv.writer(out)
    write.writerow([*pg.PLACE, *keys, "COUNT", "ANN"])
    printed = [(first, last, sex) for sex, first, last in pg._age_lines(table)] if table in pg.AGES else [(n + 1,) if keys else () for n in range(pg.TABLE_LINES[table])]
    leaves = len(pg.AGES[table]) if table in pg.AGES else pg.TABLE_LINES[table] - 1
    for line in printed:
        n = 2 * (2 * leaves if line == ("", "", "") else leaves if line[:1] == ("*",) else leaves if line == (1,) and leaves else 1)
        write.writerow(["PR-STATE", "72", geoid, "72", group, *line, *(["-888888888", "X"] if withheld else [n, ""])])
    write.writerows(extra)
    return out.getvalue().encode()


def member(folder: Path, name: str, content: bytes) -> Member:
    path = folder / name
    path.write_bytes(content)
    return Member(path, name, len(content))


def read(folder: Path, name: str, content: bytes) -> list[tuple[Any, ...]]:
    return [values for _, (_, values) in pg.read_groups(member(folder, name, content), 2020)]


def test_groups_keep_their_heading_and_lose_the_marks(tmp_path: Path) -> None:
    assert read(tmp_path, LIST, group_list()) == [
        (2020, "4016", "Central American", "Hispanic or Latino (of any race)", "2100:2199", True),
        (2020, "4999", "Garifuna", "Hispanic or Latino (of any race)", "2510", False),
        (2020, "1024", "English alone", "White alone", "1120:1124", False)]
    with pytest.raises(DamagedFileError, match="not a group"):
        read(tmp_path, LIST, group_list((77, "Too short a number", "1")))


def test_lines_say_sex_and_age(tmp_path: Path) -> None:
    found = {(row[1], row[2]): row[3:] for row in read(tmp_path, "ddhca-variables.json", variables("a"))}
    assert len(found) == 1 + 11 + 21 + 49
    assert found["T02001", 1] == ("SOMETHING", "Total", None, None, None)
    assert found["T02001", 7] == ("SOMETHING", "Total / Female", 2, None, None)
    assert found["T02003", 8] == ("SOMETHING", "Total / Male / 20 years", 1, 20, 20)
    assert found["T02002", 21] == ("SOMETHING", "Total / Female / 75 years and over", 2, 75, 115)
    with pytest.raises(DamagedFileError, match="not the line this loader expects"):
        read(tmp_path, "ddhca-variables.json", variables("a", T02001_3="!!Total:!!Male:!!18 to 44 years"))


def test_a_withheld_count_is_not_a_zero(tmp_path: Path) -> None:
    assert read(tmp_path, "ddhca_t01001.csv", counts("T01001", ["USA", "1", "0100000US", "99", "4016", 0, ""], withheld=True)) == [
        (2020, "T01001", "1024", 1, "0400000US72", None), (2020, "T01001", "4016", 1, "0100000US", 0)]
    rows = read(tmp_path, "ddhca_t02001.csv", counts("T02001"))
    assert [(row[3], row[5]) for row in rows] == [(1, 16), (2, 8), (3, 2), (4, 2), (5, 2), (6, 2), (7, 8), (8, 2), (9, 2), (10, 2), (11, 2)]


@pytest.mark.parametrize(("table", "row", "message"), [
    ("T01001", ["USA", "1", "0100000US", "99", "4016", "-888888888", ""], "annotation"),
    ("T01001", ["USA", "1", "0100000US", "99", "4016", "5", "X"], "annotation"),
    ("T01001", ["USA", "1", "0100000US", "99", "4016", "-5", ""], "annotation"),
    ("T01001", ["USA", "1", "0100000US", "99", "4016", "5", "Y"], "annotation"),
    ("T01001", ["USA", "1", "0100000US", "99", "4016", "5"], "6 cells, expected 7"),
    ("T01001", ["USA", "1", "1", "99", "4016", "5", ""], "in area"),
    ("T02001", ["USA", "1", "0100000US", "99", "4016", "0", "18", "1", "5", ""], "no line of T02001"),
    ("T04002", ["USA", "1", "0100000US", "99", "4016", "5", "5", ""], "no line of T04002"),
])
def test_a_line_outside_the_layout_stops_the_load(tmp_path: Path, table: str, row: list[str], message: str) -> None:
    letter = "a" if table < "T03" else "b"
    with pytest.raises(DamagedFileError, match=message):
        read(tmp_path, f"ddhc{letter}_{table.lower()}.csv", counts(table, row))


def test_other_columns_stop_the_load(tmp_path: Path) -> None:
    with pytest.raises(DamagedFileError, match="unexpected columns"):
        read(tmp_path, "ddhca_t01001.csv", counts("T01001").replace(b"ITERID", b"POPGROUP"))


def archive(letter: str, **files: bytes) -> bytes:
    out = io.BytesIO()
    with ZipFile(out, "w") as zipped:
        for table in pg.TABLE_LINES:
            if (table < "T03") == (letter == "a") and files.get(table) != b"":
                zipped.writestr(f"ddhc{letter}_{table.lower()}.csv", files.get(table, counts(table)))
    return out.getvalue()


Keep = Callable[[str, bytes], None]
#: Files that the product names and nothing reads.
DOCUMENTS = [name for name in (file.rsplit("/", 1)[-1] for file in products()["population_groups"].folders_for(2020)[0]["files"] if isinstance(file, str))
             if name.endswith(".pdf") or (name.endswith(".xlsx") and name != LIST)]


@pytest.fixture
def keep(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Keep]:
    """Registers a file as downloaded, the way ``download-census`` does."""
    monkeypatch.setattr(settings, "data_root", str(tmp_path))

    def register(name: str, content: bytes) -> None:
        version = uuid4()
        path = tmp_path / f"{version}{Path(name).suffix}"
        path.write_bytes(content)
        key = f"population_groups:2020:x/{name}"
        with connect() as conn:
            conn.execute(
                """INSERT INTO ingest.artifact (artifact_id, dataset_id, artifact_key, artifact_version, remote_url, local_path, checksum_sha256, bytes_downloaded, metadata, status, downloaded_at)
                SELECT %s, 'census.decennial', %s, coalesce(max(artifact_version), 0) + 1, 'https://example.gov/x', %s, %s, %s, %s, 'downloaded', now() FROM ingest.artifact WHERE dataset_id = 'census.decennial' AND artifact_key = %s""",
                (version, key, str(path), checksum(path), len(content), json.dumps({"product": "population_groups", "year": 2020}), key))

    with cloned_database():
        sync_inventory()
        register(LIST, group_list())
        for letter in "ab":
            register(f"ddhc{letter}-variables.json", variables(letter))
            register(f"2020-ddhc-{letter}.zip", archive(letter))
        for name in DOCUMENTS:
            register(name, b"documentation")
        yield register


def load() -> dict[str, Any]:
    connector = ns.NationalStatisticsConnector("population_groups", 2020)
    run_connector(connector)
    return connector.result


def query(statement: str) -> list[tuple[Any, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(statement).fetchall()]


ROWS = sum(pg.TABLE_LINES.values())


@pytest.mark.db
def test_all_tables_load_once_and_only_a_changed_file_is_read_again(keep: Keep) -> None:
    result = load()
    assert result["rows"] == {"population_group": 3, "population_group_line": ROWS, "population_group_count": ROWS}
    assert result["every_value_matches_source"]
    assert load()["already_loaded"]
    keep("2020-ddhc-b.zip", archive("b", T04001=counts("T04001", withheld=True)))
    assert load()["files"] == 6
    assert query("SELECT count(*), count(*) - count(figure) FROM fact.population_group_count") == [(ROWS, 1)]


@pytest.mark.db
@pytest.mark.parametrize(("files", "message"), [
    ({"T03003": b""}, "counts missing or too many in T03003"),
    ({"T03003": counts("T03003", group="1099")}, "no name for 1099"),
    ({"variables": variables("b").replace(b"T03003_007N", b"T03003_008N")}, "descriptions missing or too many in T03003"),
])
def test_an_incomplete_release_leaves_what_was_loaded(keep: Keep, files: dict[str, bytes], message: str) -> None:
    load()
    before = query("SELECT * FROM fact.population_group_count ORDER BY table_id, line_no")
    if "variables" in files:
        keep("ddhcb-variables.json", files["variables"])
    else:
        keep("2020-ddhc-b.zip", archive("b", **files))
    with pytest.raises(Exception, match=message):
        load()
    assert query("SELECT * FROM fact.population_group_count ORDER BY table_id, line_no") == before


@pytest.mark.db
def test_a_download_that_stopped_halfway_is_completed(keep: Keep) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM ingest.artifact WHERE artifact_key LIKE %s", ("%/2020-ddhc-b.zip",))
    fetched: list[tuple[str, int]] = []

    def fetch(product: str, year: int) -> None:
        fetched.append((product, year))
        keep("2020-ddhc-b.zip", archive("b"))

    connector = ns.NationalStatisticsConnector("population_groups", 2020, fetch=fetch)
    run_connector(connector)
    assert fetched == [("population_groups", 2020)]
    assert connector.result["rows"]["population_group_count"] == ROWS


def problems(name: str, change: str = "") -> list[str]:
    [check] = [check for check in data_checks.load_checks() if check.id == name]
    with connect() as conn:
        if change:
            conn.execute(change)
        found = data_checks._problems(conn, check)
        conn.rollback()
    return found


@pytest.mark.db
def test_the_sum_check_names_a_total_or_subtotal_that_its_parts_do_not_reach(keep: Keep) -> None:
    load()
    assert problems("population-groups-add-up") == []
    more = "UPDATE fact.population_group_count SET figure = figure + 1 WHERE table_id = '{}' AND line_no = {}"
    assert problems("population-groups-add-up", more.format("T03003", 1)) == ["2020 T03003 group 1024 area 0400000US72 Total: total 13, its parts 12"]
    changed = problems("population-groups-add-up", more.format("T02001", 2))  # men: more than their ages, and with women more than everyone
    assert [text.split("0400000US72 ")[1].split(":")[0] for text in changed] == ["Total", "Total / Male"]
    assert problems("population-groups-add-up", more.format("T02001", 2).replace("+ 1", "+ 1 * CASE line_no WHEN 2 THEN 1 ELSE -1 END").replace("line_no = 2", "line_no IN (2, (SELECT line_no FROM fact.population_group_line WHERE table_id = 'T02001' AND label = 'Total / Female'))"))


@pytest.mark.db
def test_the_completeness_check_misses_no_state_even_when_all_are_gone(keep: Keep) -> None:
    assert problems("population-groups-complete") == []
    load()
    assert "states: 1 held; 50 states, DC and Puerto Rico are 52" in problems("population-groups-complete")
    assert "states: 0 held; 50 states, DC and Puerto Rico are 52" in problems("population-groups-complete", "UPDATE fact.population_group_count SET geoid = '0500000US72001'")
