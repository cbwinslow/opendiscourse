"""Survey of election offices: signs for a missing answer, changing layouts, states' own files, and a load that leaves nothing half done."""

from __future__ import annotations

import csv
import io
import json
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import unquote
from uuid import uuid4

import pytest
from db_cluster import cloned_database

pytest.importorskip("openpyxl", reason="needs the ingest extra")
import openpyxl

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.data_checks import load_checks
from opendiscourse_research.db import connect
from opendiscourse_research.files import DamagedFileError, Member, checksum
from opendiscourse_research.ingestion import election_survey as es
from opendiscourse_research.ingestion import national_statistics as ns
from opendiscourse_research.ingestion.census_files import STATE_POSTAL, IncompleteCoverageError, products, require_whole_country, select_files
from opendiscourse_research.ingestion.connector import run_connector

HEAD = ["FIPSCode", "Jurisdiction_Name", "State_Full", "State_Abbr"]


def text(rows: list[list[Any]], encoding: str = "utf-8-sig") -> bytes:
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue().encode(encoding)


def read(tmp_path: Path, name: str, year: int, content: bytes | list[list[Any]]) -> dict[str, list[dict[str, Any]]]:
    path = tmp_path / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        book = openpyxl.Workbook()
        for row in content:
            book.active.append(row)
        book.save(tmp_path / "book.xlsx")
        (tmp_path / "book.xlsx").replace(path)
    found: dict[str, list[dict[str, Any]]] = {table.removeprefix("election_survey_"): [] for table in ns.STATISTICS["election_survey"].tables}
    for _, (table, values) in es.read_survey(Member(path, path.name, None), year):
        found[table.removeprefix("election_survey_")].append(dict(zip(ns._columns(table)[2:], values, strict=True)))
    return found


@pytest.mark.parametrize(("cell", "year", "expected"), [
    ("33806", 2014, (Decimal(33806), None, None)), ("1,040", 2010, (Decimal(1040), None, "1,040")), ("04", 2014, (Decimal(4), None, "04")), ("12.5", 2010, (Decimal("12.5"), None, None)),
    ("-999999", 2014, (None, "not_available", None)), ("-888888: Not Applicable", 2016, (None, "not_applicable", None)), ("-9999999", 2016, (None, "not_available", "-9999999")),
    ("-99", 2024, (None, "not_available", None)), ("-88", 2020, (None, "not_applicable", None)), ("-77", 2022, (None, "skipped", None)), ("VALID SKIP", 2024, (None, "skipped", None)),
    ("Does not apply", 2018, (None, "not_applicable", None)), ("-23", 2010, (Decimal(-23), None, None)), ("0.", 2016, (Decimal(0), None, "0.")), ("-888888.", 2016, (None, "not_applicable", None)),
    ("-6666666", 2016, (None, "unexplained", "-6666666")), ("-8", 2016, (None, "unexplained", "-8")), ("-8", 2010, (Decimal(-8), None, None)), ("None", 2016, (None, None, "None")),
    ("-2146826259", 2014, (None, "unexplained", "-2146826259")), ("N/A", 2012, (None, None, "N/A")), ("INFINITY", 2010, (None, None, "INFINITY")),
])
def test_an_answer_is_a_number_a_reason_or_text(cell: str, year: int, expected: tuple[Any, ...]) -> None:
    assert es.answer(cell, year) == expected


def test_a_file_becomes_offices_answers_and_questions(tmp_path: Path) -> None:
    found = read(tmp_path, "2024.csv", 2024, text([
        [*HEAD, "A1a", "A1b", "A1Comments"], ["600100000", "ALAMEDA COUNTY", "CALIFORNIA", "CA", "1000", "-99", ""], ["82575", "TOWN OF VERNON", "WISCONSIN", "WI", "0", "", "says who?"],
        ["82575", "VILLAGE OF VERNON", "WISCONSIN", "WI", "5", "", ""], ["23", "UOCAVA-ME", "MAINE", "ME", "", "", ""]]))
    assert [(row["area"], row["copy"], row["county_fips"], row["local_code"]) for row in found["area"]] == [
        ("0600100000", 1, "06001", None), ("82575", 1, None, "82575"), ("82575", 2, None, "82575"), ("23", 1, None, None)]
    assert [(row["area"], row["copy"], row["item"], row["value"], row["reason"], row["printed"]) for row in found["answer"]] == [
        ("0600100000", 1, "A1a", 1000, None, None), ("0600100000", 1, "A1b", None, "not_available", None),
        ("82575", 1, "A1a", 0, None, None), ("82575", 1, "A1Comments", None, None, "says who?"), ("82575", 2, "A1a", 5, None, None)]
    assert found["item"][0] == {"year": 2024, "item": "A1a", "title": "A1a Total Reg", "answers": None, "published_valid": 6399}


def test_a_workbook_called_xls_and_old_text_are_read(tmp_path: Path) -> None:
    head = ["State", "Jurisdiction", "FIPSCode", "QA1a", "QA1_Comment"]
    found = read(tmp_path, "2010EAVS_A_Final.xls", 2010, [head, ["AK", "ALASKA", "0200000000", 494876.0, "None"], [None] * 5])
    assert [(row["part"], row["edition"], row["state"], row["county_fips"]) for row in found["area"]] == [("A", 1, "AK", None)]
    assert [(row["item"], row["value"]) for row in found["answer"]] == [("A1a", 494876), ("A1_Comment", None)]
    old = read(tmp_path, "2016.csv", 2016, text([["FIPSCode", "State", "JurisdictionName", "A1a", "A1Comments"], ["0100100000", "AL", "AUTAUGA", "1", "\u201cactive\u201d"]], "cp1252"))
    assert old["answer"][1]["printed"] == "\u201cactive\u201d"


def test_files_a_state_sent_later_are_a_second_edition(tmp_path: Path) -> None:
    texas = read(tmp_path, "TX_2010 NVRA_SectionA_Resubmitted.xls", 2010, [["JurisID", "JurisName", "A1a", "A5Total"], ["4800100000", "ANDERSON COUNTY", 26768, 4678], ["", "", 9, 9]])
    assert [(row["edition"], row["state"]) for row in texas["area"]] == [(2, "TX")]
    assert [row["item"] for row in texas["answer"]] == ["A1a", "A5_Total"]
    illinois = read(tmp_path, "Illinois_2008_Data_All_Categories.xls", 2008, [
        ["County", *(["Applications"] * 101)], [None, "(A5)", *([None] * 100)], ["Adams", 5127, *([None] * 100)], ["TOTAL", 9, *([None] * 100)]])
    assert [(row["area"], row["state"], row["item"], row["value"]) for row in ({**illinois["area"][0], **row} for row in illinois["answer"])] == [("Adams", "IL", "IL_01", 5127)]


def test_the_second_code_of_2008_places_offices_without_a_real_code(tmp_path: Path) -> None:
    head = ["JurisID", "JurisName", "STATE_NAME", "STATE_", "A1", "FIPS_CODE"]
    found = read(tmp_path, "Combined_SectionA.xlsx", 2008, [head, *([code, "X", "X", "NH", 1, second] for code, second in (
        ("NH0001", "3300000260"), ("2502125100", "2501100000"), ("0900126620", "0900100000"), ("KY00000", "2100000000")))])
    assert [(row["county_fips"], row["local_code"], row["fips_code_printed"]) for row in found["area"]] == [
        (None, "00260", "3300000260"), ("25021", "25100", "2501100000"), ("09001", "26620", "0900100000"), (None, None, "2100000000")]


def test_an_unknown_question_or_a_sheet_without_heading_stops_the_load(tmp_path: Path) -> None:
    with pytest.raises(DamagedFileError, match="'Z9'"):
        read(tmp_path, "2024.csv", 2024, text([[*HEAD, "Z9"], ["0100100000", "AUTAUGA", "ALABAMA", "AL", "1"]]))
    with pytest.raises(DamagedFileError, match="without a heading"):
        read(tmp_path, "2024.csv", 2024, text([["Name", "A1a"], ["AUTAUGA", "1"]]))


def test_every_listed_file_is_recognised_after_the_download() -> None:
    """The publisher's addresses hold %20 for a space; the kept files have plain names."""
    survey = products()["election_survey"]
    for year in survey.years:
        chosen = select_files(survey, year, listing=lambda url: [])
        kept = [unquote(entry.name) for entry in chosen]
        assert kept and not any("%" in name for name in kept)
        for folder in survey.folders_for(year):
            require_whole_country(kept, folder, str(year))


def test_every_year_has_its_questions() -> None:
    assert set(es.items()) == set(products()["election_survey"].years)
    assert all(len(asked) > 400 for asked in es.items().values())


@pytest.mark.db
def test_a_year_loads_whole_or_not_at_all(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "data_root", str(tmp_path))
    questions = [entry[0] for entry in es.items()[2024].values()]

    def keep(states: list[str], asked: list[str]) -> None:
        version = uuid4()
        path = tmp_path / f"{version}.csv"
        path.write_bytes(text([[*HEAD, *asked], *([f"{number:02d}00100000", "X", "X", state, *(["7"] * len(asked))] for number, state in enumerate(states, start=1))]))
        with connect() as conn:
            conn.execute(
                """INSERT INTO ingest.artifact (artifact_id, dataset_id, artifact_key, artifact_version, remote_url, local_path, checksum_sha256, bytes_downloaded, metadata, status, downloaded_at)
                SELECT %s, 'eac.eavs', 'election_survey:2024:x/2024.csv', coalesce(max(artifact_version), 0) + 1, 'https://example.gov/x', %s, %s, 1, %s, 'downloaded', now()
                FROM ingest.artifact WHERE dataset_id = 'eac.eavs'""",
                (version, str(path), checksum(path), json.dumps({"product": "election_survey", "year": 2024})))
            conn.commit()

    def load() -> dict[str, Any]:
        connector = ns.NationalStatisticsConnector("election_survey", 2024)
        run_connector(connector)
        return connector.result

    def held() -> int:
        with connect() as conn:
            return conn.execute("SELECT count(*) AS n FROM fact.election_survey_answer").fetchone()["n"]  # type: ignore[index]

    states = sorted(map(str.upper, STATE_POSTAL))
    with cloned_database():
        sync_inventory()
        keep(states, questions)
        assert load()["rows"] == {"election_survey_area": 51, "election_survey_answer": 51 * len(questions), "election_survey_item": len(questions)}
        assert load()["already_loaded"]
        [check] = [item for item in load_checks() if item.id == "election-survey-matches-code-book"]
        with connect() as conn:
            details = {row["item"]: row["detail"] for row in conn.execute(check.sql).fetchall()}
        assert details["2024 A1a"] == "published 6399, held 51", "the check compares with the publisher's own count"
        for missing in ((states[1:], questions), (states, questions[1:])):
            keep(*missing)
            with pytest.raises(IncompleteCoverageError):
                load()
            assert held() == 51 * len(questions)
