"""FEC election workbooks: rounds, party lines, totals, headings inside a sheet, and a load that leaves nothing half done."""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from db_cluster import cloned_database

pytest.importorskip("openpyxl", reason="needs the ingest extra")
import openpyxl

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.files import DamagedFileError, Member, checksum
from opendiscourse_research.ingestion import national_statistics as ns
from opendiscourse_research.ingestion.census_files import (
    STATE_FIPS,
    IncompleteCoverageError,
)
from opendiscourse_research.ingestion.connector import run_connector

HEAD = [1, "STATE ABBREVIATION", "STATE", "D", "FEC ID#", "(I)", "CANDIDATE NAME (First)", "CANDIDATE NAME (Last)", "CANDIDATE NAME", "TOTAL VOTES", "PARTY",
        "PRIMARY VOTES", "PRIMARY %", "RUNOFF VOTES", "RUNOFF %", "GENERAL VOTES ", "GENERAL %", "GE WINNER INDICATOR", "FOOTNOTES"]


def line(district: str, name: str, party: str = "", general: Any = None, primary: Any = None, *, state: str = "NY", identity: str = "n/a", label: str = "") -> list[Any]:
    row: list[Any] = [None] * len(HEAD)
    row[1], row[2], row[3], row[4], row[8], row[9], row[10], row[11], row[15] = state, "New York", district, identity, name, label, party, primary, general
    return row


def workbook(path: Path, sheets: dict[str, list[list[Any]]]) -> Path:
    book = openpyxl.Workbook()
    book.remove(book.active)
    for title, content in sheets.items():
        sheet = book.create_sheet(title)
        for row in content:
            sheet.append(row)
    book.save(path)
    return path


def read(tmp_path: Path, sheets: dict[str, list[list[Any]]], year: int = 2022) -> dict[str, list[dict[str, Any]]]:
    path = workbook(tmp_path / "f.xlsx", sheets)
    found: dict[str, list[dict[str, Any]]] = {table: [] for table in ns.STATISTICS["election_results"].tables}
    for _, (table, values) in ns.STATISTICS["election_results"].read(Member(path, path.name, None), year):  # type: ignore[misc]
        found[table].append(dict(zip(ns._columns(table)[2:], values, strict=True)))
    return found


def test_party_parts_combined_lines_and_totals_are_told_apart(tmp_path: Path) -> None:
    found = read(tmp_path, {"US House Results": [
        HEAD, line("01", "Roe, Ann", "D", "[90]", "Unopposed", identity="H2NY01067"), line("01", "Roe, Ann", "WF", "[10]"),
        line("01", "Roe, Ann", "D/WF", 100), line("01", "Poe, Ed", "R", 40.0, "1,040*"), line("01", "", label="District Votes:", general=140)]})
    assert [(row["kind"], row["office"], row["district"]) for row in found["election_line"]] == [
        ("candidate", "H", "01"), ("candidate", "H", "01"), ("combined", "H", "01"), ("candidate", "H", "01"), ("total", "H", "01")]
    general = [(row["votes"], row["votes_printed"]) for row in found["election_vote"] if row["stage"] == "general"]
    assert general == [(90, "[90]"), (10, "[10]"), (100, None), (40, None), (140, None)]
    assert [(row["votes"], row["votes_printed"]) for row in found["election_vote"] if row["stage"] == "primary"] == [(None, "Unopposed"), (1040, "1,040*")]


def test_ids_districts_and_terms_are_read_and_misprints_kept(tmp_path: Path) -> None:
    found = read(tmp_path, {"US Senate Results": [
        HEAD, line("S - UNEXPIRED TERM", "A, A", "D", 1, identity="S2NY00001"), line("99.0", "B, B", "D", 1, identity="H0NY02252, H4NY02270"),
        line("H", "C, C", "D", 1, identity="H8lL02039"), line("", "D, D", "D", 1)]})["election_line"]
    assert [(row["office"], row["district"], row["term"]) for row in found] == [("S", None, "unexpired"), ("H", "99", None), ("H", None, None), (None, None, None)]
    assert [(row["fec_ids"], row["fec_id_printed"]) for row in found] == [
        (("S2NY00001",), None), (("H0NY02252", "H4NY02270"), None), (None, "H8lL02039"), (None, None)]


def test_headings_inside_a_sheet_hold_for_their_contest_only(tmp_path: Path) -> None:
    inner = line("02", "")
    inner[11], inner[13], inner[14] = "UT/02 Party Conventions", "UT/02 Primary Votes", "UT/02 Primary %"
    first = line("02", "A, A", "R", 50, "*")
    first[13], first[14] = 30, 0.6
    found = read(tmp_path, {"Special Elections": [HEAD, inner, first, line("03", "B, B", "R", 9, 8)]})
    assert [row["kind"] for row in found["election_line"]] == ["note", "candidate", "candidate"]
    assert {(row["entry"], row["stage"]): (row["votes"], row["share"], row["votes_printed"]) for row in found["election_vote"]} == {
        (2, "convention_1"): (None, None, "*"), (2, "primary"): (30, Decimal("0.6"), None), (2, "general"): (50, None, None),
        (3, "primary"): (8, None, None), (3, "general"): (9, None, None)}


def test_a_word_in_a_vote_column_does_not_make_a_candidate_a_heading(tmp_path: Path) -> None:
    row = line("01", "Cook, Adam", "D", 147036, "*")
    row[12] = "Convention"
    found = read(tmp_path, {"US House Results": [HEAD, row]})
    assert found["election_line"][0]["kind"] == "candidate"
    assert (found["election_vote"][0]["votes_printed"], found["election_vote"][0]["share_printed"]) == ("*", "Convention")


@pytest.mark.parametrize(("change", "message"), [({15: "MYSTERY VOTES"}, "unknown column"), ({15: None}, None)])
def test_an_unknown_column_stops_the_load(tmp_path: Path, change: dict[int, Any], message: str | None) -> None:
    head = [change.get(place, cell) for place, cell in enumerate(HEAD)]
    if message:
        with pytest.raises(DamagedFileError, match=message):
            read(tmp_path, {"US House Results": [head, line("01", "A, A", "D", 1)]})
    else:  # a value without a heading is kept as a note
        assert read(tmp_path, {"US House Results": [head, line("01", "A, A", "D", 77)]})["election_line"][0]["notes"] == "77"


def test_a_workbook_without_results_and_a_fraction_of_a_vote_stop_the_load(tmp_path: Path) -> None:
    with pytest.raises(DamagedFileError, match="no sheet with results"):
        read(tmp_path, {"Table 1": [["State", "Votes"]]})
    with pytest.raises(DamagedFileError, match="1.5 votes"):
        read(tmp_path, {"US House Results": [HEAD, line("01", "A, A", "D", 1.5)]})


def test_party_labels_and_the_2024_layouts(tmp_path: Path) -> None:
    names = ["STATE", "ELECTORAL VOTES", "ELECTORAL VOTE: TRUMP (R)", "ELECTORAL VOTE: HARRIS (D)", "HARRIS", "TRUMP", "WEST", "TOTAL VOTES"]
    found = read(tmp_path, {
        "Party Labels": [["AIP", "=", "American Independent"]],
        "PRES GE RESULTS": [names, ["VT", 3, None, 3, 235791, 119395, None, 355186], ["Total:", 3, None, 3, 235791, 119395, None, 355186], ["*Source:"]],
        "ME General Ballot 2024": [["STATE ABBREVIATION", "STATE", "DISTRICT", "FEC ID#", "(I)", "CANDIDATE NAME (First)", "CANDIDATE NAME (Last)", "CANDIDATE NAME", "PARTY"],
                                   ["ME", "Maine", "01", "H8ME01120", "(I)", "Chellie", "Pingree", "Pingree, Chellie", "DEM"], [None] * 8 + ["U = Unenrolled"]]}, 2024)
    assert [(row["state"], row["code"], row["party_name"]) for row in found["election_party"]] == [("", "AIP", "American Independent"), ("ME", "U", "Unenrolled")]
    president = [row for row in found["election_line"] if row["contest"] == "president_general"]
    assert [(row["kind"], row["state"], row["last_name"], row["electoral_votes"]) for row in president[:3]] == [
        ("candidate", "VT", "HARRIS", 3), ("candidate", "VT", "TRUMP", None), ("total", "VT", None, None)]
    assert president[0]["election_date"] == date(2024, 11, 5)
    assert sum(row["kind"] == "candidate" and row["contest"] == "ballot" for row in found["election_line"]) == 1


def test_a_date_and_a_state_missing_its_code(tmp_path: Path) -> None:
    head = ["1", "FEC ID", "STATE", "STATE ABBREVIATION", "GENERAL ELECTION DATE", "LAST NAME, FIRST", "PARTY", "GENERAL RESULTS"]
    found = read(tmp_path, {"Pres General Results": [
        head, [1, "P80001571", "Texas", "TX", datetime(2020, 11, 3), "A, A", "R", 5],  # noqa: DTZ001 - workbooks have no time zone
        [2, "n/a", "Texas", None, 44138, "B, B", "W", 2]]}, 2020)["election_line"]
    assert [(row["office"], row["state"], row["election_date"]) for row in found] == [("P", "TX", date(2020, 11, 3))] * 2


@pytest.mark.db
def test_a_year_replaces_itself_and_a_file_without_every_state_changes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "data_root", str(tmp_path))
    codes = [f"{a}{b}" for a in "ABCDEF" for b in "ABCDEFGHI"][: len(STATE_FIPS)]

    def keep(sheets: dict[str, list[list[Any]]]) -> None:
        version, key = uuid4(), "election_results:2022:5676/federalelections2022.xlsx"
        path = workbook(tmp_path / f"{version}.xlsx", sheets)
        with connect() as conn:
            conn.execute(
                """INSERT INTO ingest.artifact (artifact_id, dataset_id, artifact_key, artifact_version, remote_url, local_path, checksum_sha256, bytes_downloaded, metadata, status, downloaded_at)
                SELECT %s, 'fec.election_results', %s, coalesce(max(artifact_version), 0) + 1, 'https://example.gov/x', %s, %s, %s, %s, 'downloaded', now() FROM ingest.artifact WHERE artifact_key = %s""",
                (version, key, str(path), checksum(path), path.stat().st_size, json.dumps({"product": "election_results", "year": 2022}), key))

    def load(**options: Any) -> dict[str, Any]:
        connector = ns.NationalStatisticsConnector("election_results", 2022, **options)
        run_connector(connector)
        return connector.result

    with cloned_database():
        sync_inventory()
        full = [line("01", "A, A", "D", 10, state=code) for code in codes]
        keep({"US House Results": [HEAD, *full]})
        assert load()["rows"] == {"election_line": len(codes), "election_vote": len(codes), "election_party": 0}
        assert load()["already_loaded"]
        keep({"US House Results": [HEAD, *full[1:]]})
        with pytest.raises(IncompleteCoverageError, match="states and territories"):
            load()
        with connect() as conn:
            assert conn.execute("SELECT count(*) AS n FROM fact.election_line").fetchone()["n"] == len(codes)  # type: ignore[index]
