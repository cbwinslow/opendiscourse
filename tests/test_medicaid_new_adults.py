"""Medicaid's new adult group: every printed form of a number, the national row, missing states, and addresses that change."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from db_cluster import cloned_database

pytest.importorskip("openpyxl", reason="needs the ingest extra")

from opendiscourse_research import data_checks
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.files import DamagedFileError, Member, checksum
from opendiscourse_research.ingestion import census_files as cf
from opendiscourse_research.ingestion import medicaid_new_adults as adults
from opendiscourse_research.ingestion import national_statistics as ns
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.providers import census

PEOPLE = ("State,Total Medicaid Enrollees,Total VIII Group Enrollees,Total VIII Group Newly Eligible Enrollees,Total VIII Group Not Newly Eligible Enrollees,"
          "Updated Year,Updated Month,Enrollment Year,Enrollment Month,Notes")
DOLLARS = ("State,Total Computable All Medical Assistance Expenditures,Total Federal Share All Medical Assistance Expenditures,Total Computable VIII Group Expenditures,"
           "Total Federal Share VIII Group Expenditures,Total Computable VIII Group Newly Eligible Expenditures,Total Federal Share VIII Group Newly Eligible Expenditures,"
           '" ""Total Computable VIII Group Not Newly Eligible Expenditures""",Total Federal Share VIII Group Not Newly Eligible Expenditures,Quarter End Date,Updated Year,Updated Month,Notes')
NAMES = {code: name.title() for name, code in reversed(adults.STATE_CODES.items())}


def read(tmp_path: Path, name: str, *lines: str) -> list[tuple[str, tuple[Any, ...]]]:
    path = tmp_path / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return [row for _, row in adults.read_adults(Member(path, name, path.stat().st_size), 2026)]


def test_people_in_every_printed_form(tmp_path: Path) -> None:
    rows = read(
        tmp_path, "enrollment.csv", PEOPLE,
        'Idaho *,"181,532 ",74423.0,,0,2020,2,2020,6,', "Dist. Of Col. ,9,N/A,N/A,N/A,2020,2,2018,10,Late", "Totals,10,3,2,1,2020,2,2018,10,")
    assert rows == [
        ("medicaid_new_adult_enrollment", ("16", date(2020, 6, 1), "Idaho *", 181532, 74423, None, 0, None, 2020, 2, None)),
        ("medicaid_new_adult_enrollment", ("11", date(2018, 10, 1), "Dist. Of Col.", 9, None, None, None, ("new_adults", "newly_eligible", "not_newly_eligible"), 2020, 2, "Late")),
        ("medicaid_new_adult_enrollment_nation", (date(2018, 10, 1), 10, 3, 2, 1, None, 2020, 2, None))]


def test_negative_dollars_and_an_exchanged_update_date(tmp_path: Path) -> None:
    rows = read(tmp_path, "spending.csv", DOLLARS, 'Utah,"1,000",900,-5,-4,1,1,"(2,868,726)","(2,091,404)",9/30/2022,7,2021,', "National Totals,1,1,1,1,1,1,1,1,06/30/2025,2026,2,")
    assert rows == [
        ("medicaid_new_adult_spending", ("49", date(2022, 9, 30), "Utah", 1000, 900, -5, -4, 1, 1, -2868726, -2091404, None, 2021, 7, None)),
        ("medicaid_new_adult_spending_nation", (date(2025, 6, 30), *[1] * 8, None, 2026, 2, None))]


@pytest.mark.parametrize(("line", "message"), [
    ("Puerto Rica,1,1,1,1,2020,2,2020,6,", "unknown state"), ("Ohio,1.5,1,1,1,2020,2,2020,6,", "not a whole number"),
    ('Ohio,"1,00",1,1,1,2020,2,2020,6,', "not a whole number"), ("Ohio,1,1,1,1,2020,13,2020,6,", "updated in year"), ("Ohio,1,1,1", "4 values")])
def test_what_is_not_understood_stops(tmp_path: Path, line: str, message: str) -> None:
    with pytest.raises(DamagedFileError, match=message):
        read(tmp_path, "enrollment.csv", PEOPLE, line)


def test_a_new_column_stops(tmp_path: Path) -> None:
    with pytest.raises(DamagedFileError, match="unexpected columns"):
        read(tmp_path, "enrollment.csv", PEOPLE.replace("Notes", "Remarks"), "Ohio,1,1,1,1,2020,2,2020,6,")


def test_a_file_is_found_through_the_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    def file(identifier: str, *addresses: str) -> dict[str, Any]:
        return {"identifier": identifier, "distribution": [{"format": "csv", "downloadURL": address} for address in addresses]}

    listed = [file("a", "https://download.medicaid.gov/data/people-02052026.csv"), file("b", "https://example.org/x.csv"), file("c")]

    def answer(method: str, url: str) -> httpx.Response:
        request = httpx.Request(method, url)
        return httpx.Response(200, json={"dataset": listed}, request=request) if url.endswith("data.json") else httpx.Response(200, headers={"content-length": "7"}, request=request)

    monkeypatch.setattr(census, "_polite", answer)
    address = "https://data.medicaid.gov/data.json"
    assert census.catalog_entries(address, {"a": "people.csv"}) == [census.DirectoryEntry("people.csv", "https://download.medicaid.gov/data/people-02052026.csv", 7)]
    for identifier, message in (("b", "not on medicaid.gov"), ("c", "0 CSV files"), ("d", "0 CSV files")):
        with pytest.raises(ValueError, match=message):
            census.catalog_entries(address, {identifier: "x.csv"})


def test_a_new_release_is_a_new_version_of_the_same_file(monkeypatch: pytest.MonkeyPatch) -> None:
    product = cf.products()["medicaid_new_adult_group"]
    kept = []
    for release in ("02052026", "05052026"):
        monkeypatch.setattr(cf, "catalog_entries", lambda url, wanted, r=release: [census.DirectoryEntry(n, f"https://download.medicaid.gov/data/{n[:-4]}-{r}.csv", 1) for n in wanted.values()])
        connector = cf.CensusFilesConnector(product, 2026)
        connector.files = cf.select_files(product, 2026)
        kept.append([(connector._spec(e.url).artifact_key, connector._spec(e.url).filename) for e in connector.files])
    assert kept[0] == kept[1]
    assert [key for key, _ in kept[0]] == ["medicaid_new_adult_group:2026:/data/enrollment.csv", "medicaid_new_adult_group:2026:/data/spending.csv"]


Keep = Callable[[str, list[str]], None]


@pytest.fixture
def keep(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Keep]:
    monkeypatch.setattr(settings, "data_root", str(tmp_path))

    def register(name: str, lines: list[str]) -> None:
        version, key = uuid4(), f"medicaid_new_adult_group:2026:/data/{name}"
        path = tmp_path / f"{version}.csv"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        with connect() as conn:
            conn.execute(
                """INSERT INTO ingest.artifact (artifact_id, dataset_id, artifact_key, artifact_version, remote_url, local_path, checksum_sha256, bytes_downloaded, metadata, status, downloaded_at)
                SELECT %s, 'cms.medicaid_new_adult_group', %s, coalesce(max(artifact_version), 0) + 1, 'https://example.gov/x', %s, %s, %s, %s, 'downloaded', now() FROM ingest.artifact WHERE artifact_key = %s""",
                (version, key, str(path), checksum(path), path.stat().st_size, json.dumps({"product": "medicaid_new_adult_group", "year": 2026}), key))

    with cloned_database():
        sync_inventory()
        yield register


def people(*months: int, without: str = "", nation: int = 56) -> list[str]:
    """Ohio joins in February; everywhere else nobody is in the group."""
    lines = [PEOPLE]
    for month in months:
        lines += [f"{name},1,{int(code == '39' and month > 1)},0,0,2020,2,2014,{month}," for code, name in NAMES.items() if code != without]
        lines.append(f"Totals,{nation},{int(month > 1)},0,0,2020,2,2014,{month},")
    return lines


def dollars() -> list[str]:
    return [DOLLARS, *(f"{name},2,1,0,0,0,0,0,0,3/31/2014,2020,2," for name in NAMES.values()), "National Totals,112,56,0,0,0,0,0,0,3/31/2014,2020,2,"]


def load() -> dict[str, Any]:
    connector = ns.NationalStatisticsConnector("medicaid_new_adult_group", 2026)
    run_connector(connector)
    return connector.result


def problems(check: str) -> list[tuple[Any, ...]]:
    [found] = [c for c in data_checks.load_checks() if c.id == check]
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(found.sql).fetchall()]


@pytest.mark.db
def test_both_files_load_once_and_a_release_without_a_state_changes_nothing(keep: Keep) -> None:
    keep("enrollment.csv", people(1, 2, 3))
    keep("spending.csv", dollars())
    assert load()["rows"] == {"medicaid_new_adult_enrollment": 168, "medicaid_new_adult_enrollment_nation": 3, "medicaid_new_adult_spending": 56, "medicaid_new_adult_spending_nation": 1}
    assert load()["already_loaded"]
    with connect() as conn:
        starts = [tuple(row.values()) for row in conn.execute("SELECT * FROM fact.medicaid_new_adult_start WHERE first_month IS NOT NULL").fetchall()]
    assert starts == [("39", date(2014, 2, 1), date(2014, 3, 1), 2)]
    assert problems("medicaid-new-adults-add-up") == []
    assert [item for item, _ in problems("medicaid-new-adults-complete")] == ["enrollment", "spending"], "both files are complete, and old"

    keep("enrollment.csv", people(1, 2, 3, without="39"))
    with pytest.raises(cf.IncompleteCoverageError, match="3 periods without all 56"):
        load()
    keep("enrollment.csv", people(1, 3))
    with pytest.raises(cf.IncompleteCoverageError, match="2014-02-01 with 0"):
        load()
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM fact.medicaid_new_adult_enrollment").fetchone()["n"] == 168

    keep("enrollment.csv", people(1, 2))
    with pytest.raises(cf.IncompleteCoverageError, match="ends at 2014-02-01, but the loaded release goes on to 2014-03-01"):
        load()

    keep("enrollment.csv", people(1, 2, 3, nation=57))
    load()
    assert [item for item, _ in problems("medicaid-new-adults-add-up")] == ["enrollment 2014-01-01", "enrollment 2014-02-01", "enrollment 2014-03-01"]
    with connect() as conn:
        conn.execute("DELETE FROM fact.medicaid_new_adult_spending")
        conn.commit()
    assert ("spending", "not loaded") in problems("medicaid-new-adults-complete")
