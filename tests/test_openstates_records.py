"""Offices, names, pages and contact offices of people from the monthly OpenStates files."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from db_cluster import cloned_database
from typer.testing import CliRunner

from opendiscourse_research import data_checks
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.cli import app
from opendiscourse_research.db import connect
from opendiscourse_research.files import checksum
from opendiscourse_research.ingestion import openstates_records as records
from opendiscourse_research.ingestion.openstates_audit import load_openstates_field_inventory, load_unlinked_tables

COLUMNS = {table: sorted(columns) for table, columns in (load_openstates_field_inventory() | load_unlinked_tables()[0]).items() if table in records.TABLES}
ANN, BO, NEW = "ocd-person/ann", "ocd-person/bo", "ocd-person/new"


def printed(tables: dict[str, list[dict[str, str]]]) -> list[bytes]:
    """What pg_restore prints for these rows; an unnamed column is empty text."""
    lines = [b"SET client_encoding = 'UTF8';\n"]
    for table, columns in COLUMNS.items():
        lines.append(f"COPY public.{table} ({', '.join(columns)}) FROM stdin;\n".encode())
        lines += [("\t".join(row.get(c, "") for c in columns) + "\n").encode() for row in tables.get(table, [])]
        lines.append(b"\\.\n")
    return lines


def seat(number: str, person: str, **changed: str) -> dict[str, str]:
    stamp = "2026-07-01 00:00:00+00"
    return {"id": number, "person_id": person, "person_name": "Printed Name", "organization_id": "ocd-organization/house", "post_id": "\\N", "role": "member",
            "start_date": "2019-01-08", "end_date": "", "extras": "{}", "created_at": stamp, "updated_at": stamp} | changed


def month(*seats: dict[str, str], **tables: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    return {"opencivicdata_membership": list(seats), "opencivicdata_organization": [{"id": "ocd-organization/house", "name": "House", "classification": "lower"}], **tables}


Files = Callable[..., dict[str, Any]]


@pytest.fixture
def load(tmp_path: Path) -> Iterator[Files]:
    """Registers monthly files and loads them from the rows given."""
    content: dict[str, list[bytes]] = {}

    def read(path: Path, tables: Iterable[str]) -> Iterator[bytes]:
        assert set(tables) == set(COLUMNS)
        yield from content[path.stem]

    def run(again: bool = False, **months: dict[str, list[dict[str, str]]] | list[bytes]) -> dict[str, Any]:
        for name, tables in months.items():
            key = name[1:].replace("_", "-")
            content[key] = tables if isinstance(tables, list) else printed(tables)
            path = tmp_path / f"{key}.pgdump"
            path.write_text(key)
            with connect() as conn:
                conn.execute(
                    "INSERT INTO ingest.artifact (dataset_id, artifact_key, artifact_version, remote_url, local_path, checksum_sha256, status, downloaded_at) "
                    "SELECT 'openstates.dump', %s, count(*) + 1, 'https://example.org/x', %s, %s, 'downloaded', now() FROM ingest.artifact WHERE artifact_key = %s",
                    (f"data-{key}", str(path), checksum(path), f"data-{key}"))
        return records.load_people_records(again=again, read=read)

    with cloned_database():
        sync_inventory()
        yield run


def person(name: str, *numbers: str) -> str:
    with connect() as conn:
        found = str(conn.execute("INSERT INTO core.person (full_name) VALUES (%s) RETURNING person_id", (name,)).fetchone()["person_id"])
        for number in numbers:
            conn.execute("INSERT INTO core.person_identifier (person_id, namespace, external_id) VALUES (%s, 'openstates', %s)", (found, number))
    return found


def rows(query: str) -> list[tuple[Any, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(query)]


SEATS = "SELECT openstates_id, first_month, last_month, still_published FROM core.openstates_membership ORDER BY 1"


@pytest.mark.db
def test_a_record_stays_when_the_publisher_drops_it(load: Files) -> None:
    ann = person("Ann", ANN)
    load(m2026_07=month(seat("a", ANN), seat("b", ANN)))
    report = load(m2026_12=month(seat("b", ANN, role="speaker"), seat("c", BO)))
    assert rows(SEATS) == [("a", "2026-07", "2026-07", False), ("b", "2026-07", "2026-12", True), ("c", "2026-12", "2026-12", True)]
    assert rows("SELECT role FROM core.openstates_membership WHERE openstates_id = 'b'") == [("speaker",)]
    assert rows("SELECT person_id::text, person_name FROM core.openstates_membership ORDER BY openstates_id") == [(ann, "Printed Name")] * 2 + [(None, "Printed Name")]
    assert report["months"]["2026-12"]["openstates_membership"] == {"published": 2, "new": 1}
    assert report["records"]["openstates_membership"] == {"held": 3, "published": 2, "without_person": 1}


@pytest.mark.db
def test_a_loaded_month_is_not_read_again_and_an_older_one_changes_no_value(load: Files) -> None:
    load(m2026_12=month(seat("b", ANN, role="speaker")))
    assert load()["months"] == {}
    load(m2026_07=month(seat("a", ANN), seat("b", ANN)))
    before = rows("SELECT * FROM core.openstates_membership ORDER BY openstates_id")
    assert [row[1:] for row in rows(SEATS)] == [("2026-07", "2026-07", False), ("2026-07", "2026-12", True)]
    assert rows("SELECT role FROM core.openstates_membership WHERE openstates_id = 'b'") == [("speaker",)]
    assert set(load(again=True)["months"]) == {"2026-07", "2026-12"}
    assert rows("SELECT * FROM core.openstates_membership ORDER BY openstates_id") == before


@pytest.mark.db
def test_a_corrected_file_of_a_loaded_month_is_read(load: Files) -> None:
    load(m2026_12=month(seat("a", ANN), seat("b", ANN)))
    report = load(m2026_12=month(seat("a", ANN, role="speaker")))
    assert report["months"]["2026-12"]["openstates_membership"] == {"published": 1, "new": 0}
    assert rows("SELECT openstates_id, role, still_published FROM core.openstates_membership ORDER BY 1") == [("a", "speaker", True), ("b", "member", False)]


@pytest.mark.db
def test_the_order_of_loading_makes_no_difference(load: Files) -> None:
    """Both older months change a record that the newest lacks, and the person of another."""
    files = {"m2026_07": month(seat("a", ANN), seat("b", ANN)), "m2026_10": month(seat("a", ANN, role="speaker"), seat("b", BO)), "m2026_12": month(seat("b", NEW))}
    query = "SELECT openstates_id, role, person_ocd_id, person_by_month, first_month, last_month, still_published FROM core.openstates_membership ORDER BY 1"
    expected = [("a", "speaker", ANN, {"2026-07": ANN, "2026-10": ANN}, "2026-07", "2026-10", False), ("b", "member", NEW, {"2026-07": ANN, "2026-10": BO, "2026-12": NEW}, "2026-07", "2026-12", True)]
    for order in (("m2026_12", "m2026_07", "m2026_10"), ("m2026_12", "m2026_10", "m2026_07"), ("m2026_07", "m2026_10", "m2026_12")):
        for name in order:
            load(**{name: files[name]})
        assert rows(query) == expected, order
        with connect() as conn:
            conn.execute("DELETE FROM core.openstates_membership")
            conn.execute("DELETE FROM ingest.artifact a WHERE artifact_key LIKE 'data-%' AND NOT EXISTS (SELECT 1 FROM core.openstates_person_name)")
            conn.execute("DELETE FROM ingest.run_target WHERE run_id IN (SELECT run_id FROM ingest.run WHERE dataset_id = 'openstates.dump' AND parameters->>'step' = 'people records')")


@pytest.mark.db
def test_a_person_added_later_is_found_without_reading_a_file(load: Files) -> None:
    load(m2026_12=month(seat("a", ANN)))
    ann = person("Ann", ANN)
    assert load()["records"]["openstates_membership"]["without_person"] == 0
    assert rows("SELECT person_id::text FROM core.openstates_membership") == [(ann,)]


@pytest.mark.db
def test_relink_fills_records_after_a_person_is_added_and_is_idempotent(load: Files) -> None:
    load(m2026_12=month(
        seat("a", ANN),
        opencivicdata_personname=[{"id": "n", "person_id": ANN, "name": "Annie"}],
        opencivicdata_personlink=[{"id": "l", "person_id": ANN, "url": "https://example.org/a"}],
        opencivicdata_personsource=[{"id": "s", "person_id": ANN, "url": "https://example.org/s"}],
        openstates_personoffice=[{"id": "o", "person_id": ANN, "classification": "capitol"}],
    ))
    for target in records.RECORDS:
        assert rows(f"SELECT count(*) FROM core.{target} WHERE person_id IS NOT NULL") == [(0,)]
    ann = person("Ann", ANN)
    report = records.relink_people_records()
    assert report["changes"] == {target: {"filled": 1, "cleared": 0, "reassigned": 0} for target in records.RECORDS}
    assert all(counts["without_person"] == 0 for counts in report["records"].values())
    for target in records.RECORDS:
        assert rows(f"SELECT DISTINCT person_id::text FROM core.{target}") == [(ann,)]
    snapshot = {target: rows(f"SELECT openstates_id, person_id::text FROM core.{target} ORDER BY 1") for target in records.RECORDS}
    again = records.relink_people_records()
    assert again["changes"] == {target: {"filled": 0, "cleared": 0, "reassigned": 0} for target in records.RECORDS}
    assert {target: rows(f"SELECT openstates_id, person_id::text FROM core.{target} ORDER BY 1") for target in records.RECORDS} == snapshot
    invoked = CliRunner().invoke(app, ["relink-openstates-people-records"])
    assert invoked.exit_code == 0, invoked.output
    assert json.loads(invoked.output)["changes"]["openstates_person_link"] == {"filled": 0, "cleared": 0, "reassigned": 0}


@pytest.mark.db
def test_relink_leaves_an_undecided_conflict_unlinked(load: Files) -> None:
    ann, bo = person("Ann", ANN), person("Bo", BO)
    with connect() as conn:
        conn.execute(
            "INSERT INTO ingest.identity_conflict (dataset_id, kind, subject, person_ids, identifiers) "
            "VALUES ('openstates.dump', 'multiple_owners', %s, %s::uuid[], '{}')",
            (NEW, [ann, bo]),
        )
    load(m2026_12=month(seat("a", NEW), seat("b", ANN)))
    report = records.relink_people_records()
    assert rows("SELECT openstates_id, person_id::text FROM core.openstates_membership ORDER BY 1") == [("a", None), ("b", ann)]
    assert report["changes"]["openstates_membership"] == {"filled": 0, "cleared": 0, "reassigned": 0}


@pytest.mark.db
def test_records_of_an_undecided_pair_go_to_the_person_named_before_or_to_nobody(load: Files) -> None:
    """The publisher joined Ann and Bo under a new number; we have not decided."""
    ann, bo = person("Ann", ANN), person("Bo", BO)
    load(m2026_07=month(seat("a", ANN), seat("b", BO)))
    with connect() as conn:
        conn.execute("INSERT INTO ingest.identity_conflict (dataset_id, kind, subject, person_ids, identifiers) VALUES ('openstates.dump', 'multiple_owners', %s, %s::uuid[], '{}')", (NEW, [ann, bo]))
    load(m2026_12=month(seat("a", NEW), seat("b", NEW), seat("c", NEW)))
    query = "SELECT openstates_id, person_id::text, person_ocd_id, person_by_month FROM core.openstates_membership ORDER BY 1"
    assert rows(query) == [
        ("a", ann, NEW, {"2026-07": ANN, "2026-12": NEW}), ("b", bo, NEW, {"2026-07": BO, "2026-12": NEW}), ("c", None, NEW, {"2026-12": NEW})]


@pytest.mark.db
def test_the_last_decided_number_counts_also_for_a_record_that_came_later(load: Files) -> None:
    """Seat b appears in October under Ann, gets the number of the undecided pair, and then no number."""
    ann, bo = person("Ann", ANN), person("Bo", BO)
    with connect() as conn:
        conn.execute("INSERT INTO ingest.identity_conflict (dataset_id, kind, subject, person_ids, identifiers) VALUES ('openstates.dump', 'multiple_owners', %s, %s::uuid[], '{}')", (NEW, [ann, bo]))
    load(m2026_07=month(seat("a", BO)), m2026_10=month(seat("b", ANN)), m2026_12=month(seat("b", NEW)))
    found = "SELECT person_id::text, person_ocd_id, person_by_month FROM core.openstates_membership WHERE openstates_id = 'b'"
    assert rows(found) == [(ann, NEW, {"2026-10": ANN, "2026-12": NEW})]
    load(m2027_01=month(seat("b", "\\N")))
    assert rows(found) == [(ann, None, {"2026-10": ANN, "2026-12": NEW})]


@pytest.mark.db
def test_the_newest_decided_number_wins_whatever_the_order_of_loading(load: Files) -> None:
    ann, bo, cy = person("Ann", ANN), person("Bo", BO), person("Cy", "ocd-person/cy")
    with connect() as conn:
        conn.execute("INSERT INTO ingest.identity_conflict (dataset_id, kind, subject, person_ids, identifiers) VALUES ('openstates.dump', 'multiple_owners', %s, %s::uuid[], '{}')", (NEW, [ann, bo]))
    for name, number in (("m2026_12", NEW), ("m2026_07", ANN), ("m2026_11", "ocd-person/cy"), ("m2026_10", BO)):
        load(**{name: month(seat("a", number))})
    assert rows("SELECT person_id::text FROM core.openstates_membership") == [(cy,)]


@pytest.mark.db
def test_an_undecided_number_names_nobody_when_the_first_file_named_nobody(load: Files) -> None:
    ann, bo = person("Ann", ANN, NEW), person("Bo", BO)
    with connect() as conn:
        conn.execute("INSERT INTO ingest.identity_conflict (dataset_id, kind, subject, person_ids, identifiers) VALUES ('openstates.dump', 'multiple_owners', %s, %s::uuid[], '{}')", (NEW, [ann, bo]))
    load(m2026_07=month(seat("a", "\\N")), m2026_12=month(seat("a", NEW)))
    assert rows("SELECT person_id FROM core.openstates_membership") == [(None,)]


@pytest.mark.db
def test_a_seat_loses_the_organization_that_it_no_longer_names(load: Files) -> None:
    organization = uuid4()
    with connect() as conn:
        conn.execute("INSERT INTO core.organization (organization_id, name, organization_type) VALUES (%s, 'House', 'chamber')", (organization,))
        conn.execute("INSERT INTO core.organization_identifier (organization_id, namespace, external_id) VALUES (%s, 'ocd', 'ocd-organization/house')", (organization,))
    load(m2026_07=month(seat("a", ANN)))
    assert rows("SELECT organization_id FROM core.openstates_membership") == [(organization,)]
    load(m2026_12=month(seat("a", ANN, organization_id="ocd-organization/unknown")))
    assert rows("SELECT organization_id, organization_ocd_id FROM core.openstates_membership") == [(None, "ocd-organization/unknown")]


@pytest.mark.db
def test_a_record_stays_with_its_person_when_the_publisher_empties_the_name(load: Files) -> None:
    """In December 2026 the seats of 18 people named nobody any more."""
    ann = person("Ann", ANN)
    load(m2026_07=month(seat("a", ANN)))
    load(m2026_12=month(seat("a", "\\N")))
    assert rows("SELECT person_id::text, person_ocd_id, person_by_month FROM core.openstates_membership") == [(ann, None, {"2026-07": ANN})]


@pytest.mark.db
def test_every_field_is_kept_and_a_partial_date_stays_as_printed(load: Files) -> None:
    load(m2026_12=month(
        seat("a", ANN, start_date="2015-01", end_date="2027-11-30", extras='{"x": 1}', post_id="ocd-post/9"),
        opencivicdata_post=[{"id": "ocd-post/9", "label": "9", "role": "Representative", "division_id": "ocd-division/x"}],
        opencivicdata_personname=[{"id": "n", "person_id": ANN, "name": "Annie", "note": "", "start_date": "", "end_date": "2020-03-09"}],
        opencivicdata_personlink=[{"id": "l", "person_id": ANN, "url": "https://example.org/a\\\\b", "note": "home"}],
        opencivicdata_personsource=[{"id": "s", "person_id": ANN, "url": "https://example.org/s", "note": ""}],
        openstates_personoffice=[{"id": "o", "person_id": ANN, "classification": "capitol", "name": "Capitol", "address": "1 Main;Room 2", "voice": "555", "fax": ""}]))
    assert rows("SELECT start_date, start_printed, end_date::text, end_printed, extras, post_label, post_role, division_ocd_id, organization_name, organization_type FROM core.openstates_membership") == [
        (None, "2015-01", "2027-11-30", None, {"x": 1}, "9", "Representative", "ocd-division/x", "House", "lower")]
    assert rows("SELECT name, note, start_date, end_date::text FROM core.openstates_person_name") == [("Annie", None, None, "2020-03-09")]
    assert rows("SELECT url, note FROM core.openstates_person_link") == [("https://example.org/a\\b", "home")]
    assert rows("SELECT url, note FROM core.openstates_person_source") == [("https://example.org/s", None)]
    assert rows("SELECT classification, name, address, voice, fax FROM core.openstates_person_office") == [("capitol", "Capitol", "1 Main;Room 2", "555", None)]


@pytest.mark.db
@pytest.mark.parametrize(("change", "message"), [
    (lambda lines: lines[:-1], "break off"),
    (lambda lines: [line.replace(b"(address, ", b"(address, mobile, ") for line in lines], "other columns.*mobile"),
    (lambda lines: lines[: next(i for i, line in enumerate(lines) if b"openstates_personoffice" in line)], "no rows of openstates_personoffice"),
])
def test_an_unexpected_file_stores_nothing(load: Files, change: Callable[[list[bytes]], list[bytes]], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        load(m2026_12=change(printed(month(seat("a", ANN)))))
    assert rows(SEATS) == []


@pytest.mark.db
def test_the_checks_find_a_lost_record_and_a_person_without_office(load: Files) -> None:
    checks = {check.id: check for check in data_checks.load_checks()}
    complete, office = checks["openstates-people-records-complete"], checks["openstates-legislators-have-an-office"]
    person("Ann", ANN)
    load(m2026_12=month(seat("a", ANN)))
    assert rows(complete.sql) == rows(office.sql) == []
    person("Bo", BO)
    assert rows(office.sql) == [(BO, "Bo has no office")]
    with connect() as conn:
        conn.execute("DELETE FROM core.openstates_membership")
    assert rows(complete.sql) == [("core.openstates_membership", "0 held, 1 published in 2026-12")]


@pytest.mark.skipif(shutil.which("pg_restore") is None and not list(Path("/usr/lib/postgresql").glob("*/bin/pg_restore")), reason="needs pg_restore")
def test_an_unreadable_file_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / f"{uuid4()}.pgdump"
    path.write_bytes(b"not a dump")
    with pytest.raises(RuntimeError, match="could not read"):
        list(records.printed_rows(path, ["opencivicdata_post"]))
