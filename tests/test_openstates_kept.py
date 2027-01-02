"""Votes as published, from the monthly OpenStates files."""

from __future__ import annotations

import random
from datetime import UTC, datetime
from itertools import permutations
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from db_cluster import cloned_database

from opendiscourse_research import data_checks
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.files import checksum
from opendiscourse_research.ingestion import openstates_kept as kept
from opendiscourse_research.ingestion.openstates_audit import load_openstates_field_inventory, load_unlinked_tables

FIELDS = load_openstates_field_inventory() | load_unlinked_tables()[0]
Rows = dict[str, list[dict[str, str]]]


def number(n: int) -> str:
    return str(UUID(int=n))


ANN, BO, EVENT = f"ocd-person/{number(1)}", f"ocd-person/{number(2)}", f"ocd-vote/{number(9)}"


def printed(tables: Rows, group: str) -> list[bytes]:
    lines = []
    for table, _ in kept.KEPT[group].values():
        columns = sorted(FIELDS[table])
        lines.append(f"COPY public.{table} ({', '.join(columns)}) FROM stdin;\n".encode())
        lines += [("\t".join(row.get(c, "\\N") for c in columns) + "\n").encode() for row in tables.get(table, [])]
        lines.append(b"\\.\n")
    return lines


def event(**changed: str) -> dict[str, str]:
    stamp = "2026-07-01 00:00:00+00"
    return {"id": EVENT, "identifier": "", "motion_text": "Pass", "motion_classification": "{passage}", "start_date": "2026-01-02", "result": "pass", "bill_id": f"ocd-bill/{number(7)}",
            "legislative_session_id": number(8), "organization_id": "ocd-organization/house", "order": "0", "extras": "{}", "created_at": stamp, "updated_at": stamp} | changed


def vote(n: int, voter: str = "\\N", **changed: str) -> dict[str, str]:
    return {"id": number(n), "vote_event_id": EVENT, "voter_id": voter, "voter_name": "Smith", "option": "yes", "note": ""} | changed


def month(*votes: dict[str, str], events: list[dict[str, str]] | None = None) -> Rows:
    return {
        "opencivicdata_voteevent": events or [event()], "opencivicdata_personvote": list(votes),
        "opencivicdata_votecount": [{"id": number(50), "vote_event_id": EVENT, "option": "yes", "value": "2"}],
        "opencivicdata_votesource": [{"id": number(60), "vote_event_id": EVENT, "url": "https://example.org/v", "note": ""}]}


Files = Callable[..., dict[str, Any]]


@pytest.fixture
def load(tmp_path: Path) -> Iterator[Files]:
    content: dict[str, list[bytes]] = {}

    def read(path: Path, tables: Iterable[str]) -> Iterator[bytes]:
        yield from content[path.stem]

    def run(again: bool = False, group: str = "votes", **months: Rows) -> dict[str, Any]:
        for name, tables in months.items():
            key = name[1:].replace("_", "-")
            content[key] = printed(tables, group)
            path = tmp_path / f"{key}.pgdump"
            path.write_text(key)
            with connect() as conn:
                conn.execute(
                    "INSERT INTO ingest.artifact (dataset_id, artifact_key, artifact_version, remote_url, local_path, checksum_sha256, status, downloaded_at) "
                    "SELECT 'openstates.dump', %s, count(*) + 1, 'https://example.org/x', %s, %s, 'downloaded', now() FROM ingest.artifact WHERE artifact_key = %s",
                    (f"data-{key}", str(path), checksum(path), f"data-{key}"))
        return kept.load_kept_tables(group, again=again, read=read)

    with cloned_database():
        sync_inventory()
        yield run


def rows(query: str, *values: Any) -> list[tuple[Any, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(query, values or None)]


def problems(name: str) -> list[tuple[Any, ...]]:
    return rows(next(check.sql for check in data_checks.load_checks() if check.id == name))


@pytest.mark.parametrize("group", kept.KEPT)
def test_every_published_column_is_taken(group: str) -> None:
    for source, values in kept.KEPT[group].values():
        taken = " ".join(values.values()).replace('"', "")
        assert not [column for column in FIELDS[source] if f"s.{column}" not in taken and (source, column) != ("opencivicdata_searchablebill", "search_vector")], source


@pytest.mark.db
def test_votes_without_a_known_person_and_repeated_votes_are_kept(load: Files) -> None:
    report = load(m2026_07=month(vote(11, ANN), vote(12, ANN, option="no"), vote(13, note="Changed later")))
    assert report["months"]["2026-07"]["openstates_vote"] == {"published": 3, "new": 3, "changed": 0, "gone": 0}
    assert report["linked"] == {"events": 1, "published": 1, "without_roll_call": 1}
    assert rows("SELECT option, note, voter_number FROM core.openstates_vote ORDER BY openstates_id") == [("yes", None, UUID(int=1)), ("no", None, UUID(int=1)), ("yes", "Changed later", None)]
    assert rows("SELECT motion_classification, extras, bill_number, position FROM core.openstates_vote_event") == [(["passage"], None, UUID(int=7), 0)]
    assert rows("SELECT option, value FROM core.openstates_vote_count") == [("yes", 2)]
    assert problems("openstates-votes-complete") == []
    assert load()["months"] == {}


@pytest.mark.db
def test_a_large_change_puts_back_every_index_and_rule(load: Files, monkeypatch: pytest.MonkeyPatch) -> None:
    made = """SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = 'core' AND tablename = ANY(%s) ORDER BY 1, 2"""
    rules = """SELECT conrelid::regclass::text AS t, conname, pg_get_constraintdef(oid) AS rule FROM pg_constraint WHERE conrelid = ANY(%s::regclass[]) ORDER BY 1, 2"""
    tables = list(kept.KEPT["votes"])

    def shape() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        with connect() as conn:
            return conn.execute(made, (tables,)).fetchall(), conn.execute(rules, ([f"core.{t}" for t in tables],)).fetchall()

    before = shape()
    assert before[0] and before[1]
    load(m2026_07=month(vote(1, ANN), vote(2)))
    assert shape() == before
    monkeypatch.setattr(kept, "MANY", 1)
    load(m2026_12=month(vote(1), vote(3)))
    assert shape() == before


@pytest.mark.db
@pytest.mark.parametrize("many", [kept.MANY, 1])
def test_a_new_month_changes_only_what_changed(load: Files, monkeypatch: pytest.MonkeyPatch, many: int) -> None:
    """Vote 11 loses its person, 12 stays, 13 goes away, 14 is new."""
    monkeypatch.setattr(kept, "MANY", many)  # with 1 the indexes are dropped and built again
    load(m2026_07=month(vote(11, ANN), vote(12, BO), vote(13)))
    report = load(m2026_12=month(vote(11), vote(12, BO), vote(14)))
    assert report["months"]["2026-12"]["openstates_vote"] == {"published": 3, "new": 1, "changed": 1, "gone": 1}
    assert report["months"]["2026-12"]["openstates_vote_event"] == {"published": 1, "new": 0, "changed": 0, "gone": 0}
    expected = [(11, None, UUID(int=1), "2026-07", None), (12, UUID(int=2), None, "2026-07", None), (13, None, None, "2026-07", "2026-12"), (14, None, None, "2026-12", None)]
    query = "SELECT openstates_id, voter_number, former_voter_number, first_month, gone_month FROM core.openstates_vote ORDER BY 1"
    assert rows(query) == [(UUID(int=n), *rest) for n, *rest in expected]
    load(m2027_01=month(vote(11, ANN), vote(12, BO), vote(13), vote(14)))
    assert rows("SELECT gone_month FROM core.openstates_vote WHERE openstates_id = %s", number(13)) == [(None,)]


@pytest.mark.db
@pytest.mark.parametrize("many", [kept.MANY, 1])
def test_an_older_month_adds_what_later_ones_lack(load: Files, monkeypatch: pytest.MonkeyPatch, many: int) -> None:
    monkeypatch.setattr(kept, "MANY", many)  # with 1 the indexes are dropped and built again
    load(m2026_12=month(vote(11), vote(12, BO, option="no")))
    load(m2026_07=month(vote(11, ANN), vote(12, BO), vote(13)))
    assert rows("SELECT option, voter_number, former_voter_number, first_month, gone_month FROM core.openstates_vote ORDER BY openstates_id") == [
        ("yes", None, UUID(int=1), "2026-07", None), ("no", UUID(int=2), None, "2026-07", None), ("yes", None, None, "2026-07", "2026-12")]
    load(m2026_10=month(vote(11), vote(13)))
    assert rows("SELECT gone_month FROM core.openstates_vote WHERE openstates_id = %s", number(13)) == [("2026-12",)]
    assert problems("openstates-votes-complete") == []


@pytest.mark.db
def test_the_last_other_voter_is_kept_whatever_the_order_of_loading(load: Files) -> None:
    files = {"m2026_07": number(1), "m2026_10": number(2), "m2026_11": number(3), "m2026_12": number(4)}
    for order in (("m2026_12", "m2026_07", "m2026_11", "m2026_10"), tuple(sorted(files)), tuple(sorted(files, reverse=True))):
        for name in order:
            load(**{name: month(vote(11, f"ocd-person/{files[name]}"))})
        assert rows("SELECT voter_number, former_voter_number, former_month, first_month, gone_month FROM core.openstates_vote") == [
            (UUID(int=4), UUID(int=3), "2026-11", "2026-07", None)], order
        with connect() as conn:
            conn.execute("DELETE FROM core.openstates_vote")
            conn.execute("DELETE FROM ingest.run_target WHERE run_id IN (SELECT run_id FROM ingest.run WHERE dataset_id = 'openstates.dump' AND parameters->>'step' = 'votes')")
            conn.execute("DELETE FROM ingest.artifact WHERE dataset_id = 'openstates.dump' AND artifact_key LIKE 'data-%'")


@pytest.mark.db
def test_a_vote_missing_from_a_month_keeps_its_last_values_and_the_month_that_printed_its_voter(load: Files) -> None:
    held = "SELECT option, voter_number, former_voter_number, former_month, first_month, gone_month FROM core.openstates_vote WHERE openstates_id = %s"
    load(m2026_12=month(vote(1)))
    load(m2026_07=month(vote(1), vote(11, ANN)))
    load(m2026_11=month(vote(1)))
    assert rows(held, number(11)) == [("yes", UUID(int=1), None, None, "2026-07", "2026-11")]
    load(m2026_10=month(vote(1), vote(11, BO, option="no")))
    assert rows(held, number(11)) == [("no", UUID(int=2), UUID(int=1), "2026-07", "2026-07", "2026-11")]


@pytest.mark.db
def test_a_corrected_file_of_a_loaded_month_may_leave_out_and_change_votes(load: Files) -> None:
    held = "SELECT voter_number, former_voter_number, former_month, first_month, gone_month FROM core.openstates_vote ORDER BY openstates_id"
    load(m2026_07=month(vote(1)))
    load(m2026_12=month(vote(1), vote(2), vote(3, ANN)))
    load(m2026_12=month(vote(1), vote(3, BO)))
    assert rows(held) == [(None, None, None, "2026-07", None), (None, None, None, "2026-12", "2026-12"), (UUID(int=2), None, None, "2026-12", None)]
    assert problems("openstates-votes-complete") == []
    load(m2026_07=month(vote(4)))
    assert rows("SELECT openstates_id, first_month, gone_month FROM core.openstates_vote WHERE openstates_id IN (%s, %s) ORDER BY 1", number(1), number(4)) == [
        (UUID(int=1), "2026-07", None), (UUID(int=4), "2026-07", "2026-12")]
    load(m2026_07=month(vote(5)))
    assert rows("SELECT openstates_id, first_month, gone_month FROM core.openstates_vote WHERE openstates_id IN (%s, %s) ORDER BY 1", number(4), number(5)) == [
        (UUID(int=4), "2026-07", "2026-07"), (UUID(int=5), "2026-07", "2026-12")]


@pytest.mark.db
def test_the_order_of_loading_does_not_matter(load: Files) -> None:
    """Votes that come, go, come back and change their voter and choice, in every order of four months."""
    chance, names = random.Random(7), ("m2026_07", "m2026_09", "m2026_10", "m2026_12")
    files = {name: month(vote(99), *(vote(n, f"ocd-person/{number(chance.choice((1, 2, 3)))}", option=chance.choice(("yes", "no"))) for n in range(10, 50) if chance.random() < 0.6))
             for name in names}
    results, sources = {}, tuple(source for source, _ in kept.KEPT["votes"].values())
    query = "SELECT openstates_id, option, voter_number, former_voter_number, former_month, first_month, gone_month FROM core.openstates_vote ORDER BY 1"
    with connect() as conn:  # one connection and no commit: 24 orders of four full loads take minutes
        for order in permutations(names):
            loaded: set[str] = set()
            with conn.cursor() as cur:
                for name in order:
                    kept.take(cur, iter(printed(files[name], "votes")), sources)
                    kept._merge(cur, "openstates_vote", kept.KEPT["votes"]["openstates_vote"], name[1:].replace("_", "-"), loaded)
                    cur.execute(f"DROP TABLE IF EXISTS {', '.join('_os_' + source for source in sources)}")
                    loaded.add(name[1:].replace("_", "-"))
                results[order] = [tuple(row.values()) for row in cur.execute(query)]
            conn.rollback()
    first = results[names]
    assert len(first) > 30
    for order, result in results.items():
        assert result == first, order


def test_a_replaced_file_is_read_with_the_months_before_it() -> None:
    def plan(again: bool = False, **history: dict[str, tuple[int, int]]) -> list[tuple[str, bool]]:
        return kept.months_to_read({"2026-07": "a", "2026-10": "b", "2026-12": "c"}, {m[1:].replace("_", "-"): files for m, files in history.items()}, again=again)

    july, october, december = {"a": (1, 1)}, {"b": (2, 2)}, {"c": (3, 3)}
    assert plan() == [("2026-07", False), ("2026-10", False), ("2026-12", False)]
    assert plan(m2026_07=july, m2026_12=december) == [("2026-10", False)]
    assert plan(m2026_07=july, m2026_10=october, m2026_12=december) == []
    assert plan(True, m2026_07=july, m2026_10=october, m2026_12=december) == [("2026-07", False), ("2026-10", False), ("2026-12", False)]
    assert plan(m2026_07=july, m2026_10={"old": (2, 2)}) == [("2026-10", True), ("2026-07", True), ("2026-12", False)]
    # stopped after October's new file: July still waits, and is done once it was read after October
    assert plan(m2026_07=july, m2026_10={"old": (2, 2), "b": (4, 4)}, m2026_12=december) == [("2026-07", True)]
    assert plan(m2026_07={"a": (1, 5)}, m2026_10={"old": (2, 2), "b": (4, 4)}, m2026_12=december) == []


@pytest.mark.db
def test_a_stopped_repair_goes_on_and_forgets_the_voter_of_the_replaced_file(load: Files, monkeypatch: pytest.MonkeyPatch) -> None:
    held = "SELECT option, voter_number, former_voter_number, former_month, gone_month FROM core.openstates_vote WHERE openstates_id = %s"
    load(m2026_07=month(vote(1), vote(11, ANN)))
    load(m2026_10=month(vote(1), vote(11, BO)))
    load(m2026_12=month(vote(1), vote(11, f"ocd-person/{number(3)}", option="no")))
    merge = kept._merge

    def stop(cur: Any, target: str, published: Any, name: str, *rest: Any, **options: Any) -> Any:
        if name == "2026-10":
            raise RuntimeError("stopped")
        return merge(cur, target, published, name, *rest, **options)

    monkeypatch.setattr(kept, "_merge", stop)
    with pytest.raises(RuntimeError, match="stopped"):
        load(m2026_12=month(vote(1)))
    monkeypatch.setattr(kept, "_merge", merge)
    assert list(load()["months"]) == ["2026-10", "2026-07"]
    assert rows(held, number(11)) == [("yes", UUID(int=2), UUID(int=1), "2026-07", "2026-12")]
    assert load()["months"] == {}


@pytest.mark.db
def test_random_histories_with_late_and_replaced_files_end_as_the_files_say(load: Files) -> None:
    """After every finished step a row has the values of the last file that has it, is gone in the loaded month after that one, and
    names the last other voter that an earlier file printed. Some steps are stopped halfway and go on in the next."""
    chance, sources = random.Random(11), tuple(source for source, _ in kept.KEPT["votes"].values())
    names, finished = [f"2026-{n:02d}" for n in range(1, 13)], 0
    with connect() as conn:
        for _ in range(40):
            files: dict[str, dict[int, tuple[int, str]]] = {}
            versions: dict[str, str] = {}
            history: dict[str, dict[str, tuple[int, int]]] = {}
            clock = 0
            with conn.cursor() as cur:
                for step in range(6):
                    changed = chance.choice(sorted(files)) if files and chance.random() < 0.4 else chance.choice(names)
                    files[changed] = {n: (chance.choice((1, 2, 3)), chance.choice(("yes", "no"))) for n in range(10, 22) if chance.random() < 0.5} | {99: (1, "yes")}
                    versions[changed] = str(step)
                    todo = kept.months_to_read(versions, history)
                    stopped = chance.randrange(len(todo)) if chance.random() < 0.3 else len(todo)
                    for name, repair in todo[:stopped]:
                        kept.take(cur, iter(printed(month(*(vote(n, f"ocd-person/{number(who)}", option=choice) for n, (who, choice) in files[name].items())), "votes")), sources)
                        kept._merge(cur, "openstates_vote", kept.KEPT["votes"]["openstates_vote"], name, set(history), repair=repair,
                                    replaced_file=name in history and versions[name] not in history[name])
                        cur.execute(f"DROP TABLE IF EXISTS {', '.join('_os_' + source for source in sources)}")
                        clock += 1
                        loads = history.setdefault(name, {})
                        loads[versions[name]] = (loads.get(versions[name], (clock, clock))[0], clock)
                    if stopped < len(todo):
                        continue
                    finished += 1
                    stored = {row["openstates_id"].int: row for row in cur.execute("SELECT * FROM core.openstates_vote").fetchall()}
                    assert set(stored) >= {n for votes in files.values() for n in votes}
                    for n, row in stored.items():
                        having = sorted(m for m in files if n in files[m])
                        if not having:  # only replaced files had it
                            assert row["gone_month"] == row["first_month"]
                            continue
                        who, choice = files[having[-1]][n]
                        other = [m for m in having if files[m][n][0] != who]
                        assert (row["voter_number"].int, row["option"]) == (who, choice)
                        assert row["gone_month"] == min((m for m in files if m > having[-1]), default=None)
                        assert row["first_month"] <= having[0]
                        assert row["former_month"] == (other[-1] if other else None)
                        assert row["former_voter_number"] == (UUID(int=files[other[-1]][n][0]) if other else None)
            conn.rollback()
    assert finished > 100


@pytest.mark.db
def test_the_view_finds_the_person_by_number_and_leaves_undecided_pairs_alone(load: Files) -> None:
    with connect() as conn:
        ids = {}
        for name, ocd in (("Ann", ANN), ("Bo", BO)):
            ids[name] = conn.execute("INSERT INTO core.person (full_name) VALUES (%s) RETURNING person_id", (name,)).fetchone()["person_id"]
            conn.execute("INSERT INTO core.person_identifier (person_id, namespace, external_id) VALUES (%s, 'openstates', %s)", (ids[name], ocd))
    load(m2026_07=month(vote(11, ANN), vote(12, BO), vote(13)))
    load(m2026_12=month(vote(11, BO), vote(12, BO), vote(13)))
    query = "SELECT person_id FROM core.openstates_vote_detail ORDER BY openstates_id"
    assert rows(query) == [(ids["Bo"],), (ids["Bo"],), (None,)]
    with connect() as conn:
        conn.execute("INSERT INTO ingest.identity_conflict (dataset_id, kind, subject, person_ids, identifiers) VALUES ('openstates.dump', 'multiple_owners', %s, %s::uuid[], '{}')", (BO, list(ids.values())))
    assert rows(query) == [(ids["Ann"],), (None,), (None,)]


@pytest.mark.db
def test_an_event_points_at_our_roll_call(load: Files) -> None:
    roll_call = uuid4()
    with connect() as conn:
        conn.execute("INSERT INTO core.roll_call (roll_call_id, jurisdiction, legislative_session, chamber, external_id, ocd_id) VALUES (%s, 'oh', '1', 'lower', 'x', %s)", (roll_call, EVENT))
    assert load(m2026_07=month(vote(11)))["linked"]["without_roll_call"] == 0
    assert rows("SELECT roll_call_id FROM core.openstates_vote_event") == [(roll_call,)]


@pytest.mark.db
def test_a_file_that_breaks_a_rule_stores_nothing(load: Files) -> None:
    with pytest.raises(Exception, match="invalid input syntax for type uuid"):
        load(m2026_07=month(vote(11, "ocd-organization/x")))
    assert rows("SELECT count(*) FROM core.openstates_vote_event") == [(0,)]


@pytest.mark.db
def test_the_check_reports_votes_without_an_event_and_missing_rows(load: Files) -> None:
    load(m2026_07=month(vote(11), vote(12)))
    with connect() as conn:
        conn.execute("DELETE FROM core.openstates_vote WHERE openstates_id = %s", (number(12),))
        conn.execute("DELETE FROM core.openstates_vote_event")
    found = dict(problems("openstates-votes-complete"))
    assert found["core.openstates_vote"] == "1 held, 2 published in 2026-07" and "core.openstates_vote_event" in found and found["votes without their event"] == "1"


def records_month(*bills: tuple[int, str, str], sponsors: tuple[str, ...] = ("Smith",), session: str = "217", state: str = "state:nj/") -> Rows:
    """Bills as (number, printed number, last change), each with one step and these sponsors."""
    return {
        "opencivicdata_legislativesession": [{"id": number(8), "jurisdiction_id": f"ocd-jurisdiction/country:us/{state}government", "identifier": session, "name": "Session", "classification": "",
            "start_date": "2026-01-01", "end_date": "", "active": "t"}],
        "opencivicdata_bill": [{"id": f"ocd-bill/{number(n)}", "legislative_session_id": number(8), "identifier": printed_number, "title": "Water", "classification": "{bill}", "subject": "{}",
            "latest_action_description": "", "citations": "[]", "extras": "{}", "created_at": stamp, "updated_at": stamp} for n, printed_number, stamp in bills],
        "opencivicdata_billaction": [{"id": number(n + 100), "bill_id": f"ocd-bill/{number(n)}", "order": "1", "date": "2026-01-02", "description": "Introduced", "classification": "{}",
            "organization_id": "ocd-organization/x"} for n, _, _ in bills],
        "opencivicdata_billsponsorship": [{"id": number(n + 200 + i), "bill_id": f"ocd-bill/{number(n)}", "name": name, "entity_type": "person", "primary": "t" if i == 0 else "f",
            "classification": "primary"} for n, _, _ in bills for i, name in enumerate(sponsors)]}


EARLY, LATE = "2026-07-01 00:00:00+00", "2026-12-01 00:00:00+00"


INDEXES = "SELECT indexdef FROM pg_indexes WHERE schemaname = 'core' AND tablename = 'openstates_bill' ORDER BY 1"


@pytest.mark.db
@pytest.mark.parametrize("many", [kept.MANY, 1])
def test_bills_are_joined_by_number_or_by_session_type_and_number(load: Files, monkeypatch: pytest.MonkeyPatch, many: int) -> None:
    """Whether the links are written row by row or, as in a first load, with the indexes dropped and built again."""
    monkeypatch.setattr(kept, "MANY", many)
    indexes = rows(INDEXES)
    with connect() as conn:
        conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, ocd_id) VALUES ('nj', '217', 'hjrca', '3', %s), ('us', '119', 's', '12', NULL)", (f"ocd-bill/{number(7)}",))
    # A bill listed twice is one of ours; one that we do not hold is reported.
    report = load(group="bill-records", m2026_07=records_month((7, "HJRCA 3", EARLY), (9, "HJR CA3", EARLY), (10, "A 5", EARLY)))
    assert report["linked"] == {"bills": 3, "published": 3, "without_bill": 1}
    assert rows("SELECT o.identifier, b.bill_type FROM core.openstates_bill o LEFT JOIN core.bill b USING (bill_id) ORDER BY 1") == [("A 5", None), ("HJR CA3", "hjrca"), ("HJRCA 3", "hjrca")]
    assert problems("openstates-bills-joined") == [("ocd-jurisdiction/country:us/state:nj/government 217", "1 bills, such as A 5")]
    # A federal bill is found by Congress, type and number. The bills that left the publication keep their link and are no problem any more.
    report = load(group="bill-records", m2026_12=records_month((11, "S 12", LATE), session="119", state=""))
    assert report["linked"] == {"bills": 4, "published": 1, "without_bill": 0}
    assert rows("SELECT b.jurisdiction FROM core.openstates_bill o JOIN core.bill b USING (bill_id) WHERE o.identifier = 'S 12'") == [("us",)]
    assert rows(INDEXES) == indexes
    assert problems("openstates-bills-joined") == []
    # A corrected number takes the bill to another of ours, or to none.
    with connect() as conn:
        conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number) VALUES ('us', '119', 's', '13')")
    for corrected, ours in (("S 13", "13"), ("S 14", None), ("S 0012", "12"), ("S 12", "12")):
        load(group="bill-records", m2026_12=records_month((11, corrected, LATE), session="119", state=""))
        assert rows("SELECT b.bill_number FROM core.openstates_bill o LEFT JOIN core.bill b USING (bill_id) WHERE o.gone_month IS NULL") == [(ours,)]
    # Our bill may be removed and loaded again: the next load joins it once more.
    with connect() as conn:
        conn.execute("DELETE FROM core.bill WHERE jurisdiction = 'us'")
        assert problems("openstates-bills-joined") == []
    assert [row[1] for row in problems("openstates-bills-joined")] == ["1 bills, such as S 12"]


@pytest.mark.db
def test_a_withdrawn_sponsor_and_the_last_values_of_a_bill_are_kept(load: Files) -> None:
    load(group="bill-records", m2026_07=records_month((7, "A 1", EARLY), sponsors=("Smith", "Jones")))
    report = load(group="bill-records", m2026_12=records_month((7, "A 1", LATE)))
    assert report["months"]["2026-12"]["openstates_bill"] == {"published": 1, "new": 0, "changed": 1, "gone": 0}
    assert rows("SELECT name, is_primary, first_month, gone_month FROM core.openstates_bill_sponsorship ORDER BY name") == [("Jones", False, "2026-07", "2026-12"), ("Smith", True, "2026-07", None)]
    assert rows("SELECT publisher_updated_at, subjects, citations FROM core.openstates_bill") == [(datetime(2026, 12, 1, tzinfo=UTC), None, None)]
    assert problems("openstates-bill-details-complete") == []
    with connect() as conn:
        conn.execute("DELETE FROM core.openstates_bill_action")
        conn.execute("DELETE FROM core.openstates_session")
    assert problems("openstates-bill-details-complete") == [
        ("core.openstates_bill_action", "0 held, 1 published in 2026-12"), ("core.openstates_session", "0 held, 1 published in 2026-12")]


def bill_month(*versions: int) -> Rows:
    bill = f"ocd-bill/{number(7)}"
    return {
        "opencivicdata_billabstract": [{"id": number(20), "bill_id": bill, "abstract": "What it does", "note": "summary"}],
        "opencivicdata_billversion": [{"id": number(n), "bill_id": bill, "note": "Enrolled", "date": "2026", "classification": "", "extras": "{}"} for n in versions],
        "opencivicdata_billversionlink": [{"id": number(n + 100), "version_id": number(n), "media_type": "text/html", "url": f"https://example.org/{n}"} for n in versions],
        "opencivicdata_relatedbill": [{"id": number(40), "bill_id": bill, "identifier": "S1", "legislative_session": "217", "relation_type": "companion"}],
        "opencivicdata_billactionrelatedentity": [{"id": number(41), "action_id": number(42), "name": "Health", "entity_type": "organization"}]}


@pytest.mark.db
def test_details_of_bills_are_stored_and_joined_with_our_bill(load: Files) -> None:
    report = load(group="bills", m2026_07=bill_month(31, 32))
    assert report["linked"] == {"versions": 2, "without_bill": 2}
    with connect() as conn:
        conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, ocd_id) VALUES ('nj', '217', 'a', '1', %s)", (f"ocd-bill/{number(7)}",))
        conn.execute("INSERT INTO core.openstates_bill (bill_number, session_number, identifier, title, bill_id, first_month) SELECT %s, %s, 'A 1', '', bill_id, '2026-07' FROM core.bill", (number(7), number(8)))
    report = load(group="bills", m2026_12=bill_month(32))
    assert report["linked"] == {"versions": 1, "without_bill": 0}
    assert report["months"]["2026-12"]["openstates_bill_version_link"] == {"published": 1, "new": 0, "changed": 0, "gone": 1}
    assert rows("SELECT jurisdiction, note, date_printed, classification, url, gone_month FROM core.openstates_bill_version_detail ORDER BY url") == [
        ("nj", "Enrolled", "2026", None, "https://example.org/31", "2026-12"), ("nj", "Enrolled", "2026", None, "https://example.org/32", None)]
    assert rows("SELECT identifier, related_bill_number FROM core.openstates_bill_relation") == [("S1", None)]
    assert problems("openstates-bill-details-complete") == []
    with connect() as conn:
        conn.execute("DELETE FROM core.openstates_bill_abstract")
    assert problems("openstates-bill-details-complete") == [("core.openstates_bill_abstract", "0 held, 1 published in 2026-12")]


BILL, N = f"ocd-bill/{number(7)}", UUID
MEETING, NJ = f"ocd-event/{number(70)}", "ocd-jurisdiction/country:us/state:nj/government"
MADE = {"created_at": "2026-01-01 00:00:00+00", "updated_at": "2026-01-02 00:00:00+00"}
STAMPS = {"publisher_created_at": datetime(2026, 1, 1, tzinfo=UTC), "publisher_updated_at": datetime(2026, 1, 2, tzinfo=UTC)}
CAMDEN, HOUSE = "ocd-division/country:us/state:nj/place:camden", f"ocd-organization/{number(31)}"
AREA = {f"{kind}{i}": f"{kind}-{i}" for i in range(1, 8) for kind in ("subtype", "subid")}
#: Published table -> a row with every column filled, and what each column of our table must hold.
FILLED: dict[str, dict[str, tuple[dict[str, str], dict[str, Any]]]] = {"register": {
    "opencivicdata_jurisdiction": (
        {"id": NJ, "name": "New Jersey", "url": "https://example.org/nj", "classification": "state", "division_id": CAMDEN, "extras": '{"a": 1}',
         "latest_bill_update": "2026-01-01 00:00:00+00", "latest_people_update": "2026-01-02 00:00:00+00"} | MADE,
        {"jurisdiction_ocd_id": NJ, "name": "New Jersey", "url": "https://example.org/nj", "classification": "state", "division_ocd_id": CAMDEN,
         "latest_bill_update": datetime(2026, 1, 1, tzinfo=UTC), "latest_people_update": datetime(2026, 1, 2, tzinfo=UTC), "extras": {"a": 1}} | STAMPS),
    "opencivicdata_division": (
        {"id": CAMDEN, "name": "Camden", "country": "us", "redirect_id": "ocd-division/country:us"} | AREA,
        {"division_ocd_id": CAMDEN, "name": "Camden", "country": "us"} | AREA | {"redirect_ocd_id": "ocd-division/country:us"}),
    "opencivicdata_organization": (
        {"id": HOUSE, "name": "Assembly", "classification": "lower", "jurisdiction_id": NJ, "parent_id": "ocd-organization/x", "links": '[{"url": "l"}]', "sources": '[{"url": "s"}]',
         "other_names": '[{"name": "o"}]', "extras": '{"a": 1}'} | MADE,
        {"organization_ocd_id": HOUSE, "name": "Assembly", "classification": "lower", "jurisdiction_ocd_id": NJ, "parent_ocd_id": "ocd-organization/x", "links": [{"url": "l"}],
         "sources": [{"url": "s"}], "other_names": [{"name": "o"}], "extras": {"a": 1}} | STAMPS),
    "opencivicdata_post": (
        {"id": "ocd-post/1", "label": "5", "role": "Member", "division_id": CAMDEN, "organization_id": HOUSE, "maximum_memberships": "2", "extras": '{"a": 1}'} | MADE,
        {"post_ocd_id": "ocd-post/1", "label": "5", "role": "Member", "division_ocd_id": CAMDEN, "organization_ocd_id": HOUSE, "maximum_memberships": 2, "extras": {"a": 1}} | STAMPS),
    "opencivicdata_person": (
        {"id": ANN, "name": "Ann Smith", "family_name": "Smith", "given_name": "Ann", "image": "https://example.org/i", "gender": "Female", "biography": "b", "birth_date": "1960",
         "death_date": "2025-01-02", "primary_party": "Independent", "current_jurisdiction_id": NJ, "current_role": '{"district": 5}', "email": "ann@example.org", "extras": '{"a": 1}'} | MADE,
        {"person_number": N(int=1), "name": "Ann Smith", "family_name": "Smith", "given_name": "Ann", "image": "https://example.org/i", "gender": "Female", "biography": "b",
         "birth_printed": "1960", "death_printed": "2025-01-02", "primary_party": "Independent", "current_jurisdiction_ocd_id": NJ, "role_now": {"district": 5}, "email": "ann@example.org",
         "extras": {"a": 1}} | STAMPS),
    "opencivicdata_personidentifier": (
        {"id": number(90), "person_id": ANN, "identifier": "NJL1", "scheme": "legacy_openstates"},
        {"openstates_id": N(int=90), "person_number": N(int=1), "identifier": "NJL1", "scheme": "legacy_openstates"}),
}, "bill-records": {
    "opencivicdata_legislativesession": (
        {"id": number(8), "jurisdiction_id": NJ, "identifier": "217", "name": "217th", "classification": "primary", "start_date": "2026-01-01", "end_date": "2027-12-31", "active": "t"},
        {"session_number": N(int=8), "jurisdiction_ocd_id": NJ, "identifier": "217", "name": "217th", "classification": "primary", "start_printed": "2026-01-01", "end_printed": "2027-12-31", "active": True}),
    "opencivicdata_bill": (
        {"id": BILL, "legislative_session_id": number(8), "identifier": "A 1", "title": "Water", "classification": "{bill}", "subject": "{Health}", "from_organization_id": "ocd-organization/x",
         "first_action_date": "2026-01-02", "latest_action_date": "2026-03-04", "latest_action_description": "Signed", "latest_passage_date": "2026-02-03", "citations": '[{"c": 1}]', "extras": '{"a": 1}',
         "created_at": "2026-01-01 00:00:00+00", "updated_at": "2026-01-02 00:00:00+00"},
        {"bill_number": N(int=7), "session_number": N(int=8), "identifier": "A 1", "title": "Water", "classification": ["bill"], "subjects": ["Health"], "from_organization_ocd_id": "ocd-organization/x",
         "first_action_printed": "2026-01-02", "latest_action_printed": "2026-03-04", "latest_action_description": "Signed", "latest_passage_printed": "2026-02-03", "citations": [{"c": 1}],
         "extras": {"a": 1}, "publisher_created_at": datetime(2026, 1, 1, tzinfo=UTC), "publisher_updated_at": datetime(2026, 1, 2, tzinfo=UTC)}),
    "opencivicdata_billaction": (
        {"id": number(30), "bill_id": BILL, "order": "3", "date": "2026-01-02", "description": "Read", "classification": "{reading-1}", "organization_id": "ocd-organization/x"},
        {"openstates_id": N(int=30), "bill_number": N(int=7), "position": 3, "date_printed": "2026-01-02", "description": "Read", "classification": ["reading-1"], "organization_ocd_id": "ocd-organization/x"}),
    "opencivicdata_billsponsorship": (
        {"id": number(32), "bill_id": BILL, "name": "Ann", "entity_type": "person", "primary": "t", "classification": "primary", "organization_id": "ocd-organization/x", "person_id": ANN},
        {"openstates_id": N(int=32), "bill_number": N(int=7), "name": "Ann", "entity_type": "person", "is_primary": True, "classification": "primary", "organization_ocd_id": "ocd-organization/x", "person_number": N(int=1)}),
    "opencivicdata_billdocument": (
        {"id": number(33), "bill_id": BILL, "note": "Fiscal note", "date": "2026", "classification": "fiscal-note", "extras": '{"a": 1}'},
        {"openstates_id": N(int=33), "bill_number": N(int=7), "note": "Fiscal note", "date_printed": "2026", "classification": "fiscal-note", "extras": {"a": 1}}),
}, "bills": {
    "opencivicdata_billabstract": (
        {"id": number(20), "bill_id": BILL, "abstract": "What it does", "note": "summary"},
        {"openstates_id": N(int=20), "bill_number": N(int=7), "abstract": "What it does", "note": "summary"}),
    "opencivicdata_billidentifier": (
        {"id": number(21), "bill_id": BILL, "identifier": "A 1"}, {"openstates_id": N(int=21), "bill_number": N(int=7), "identifier": "A 1"}),
    "opencivicdata_billsource": (
        {"id": number(22), "bill_id": BILL, "url": "https://example.org/s", "note": "page"},
        {"openstates_id": N(int=22), "bill_number": N(int=7), "url": "https://example.org/s", "note": "page"}),
    "opencivicdata_billtitle": (
        {"id": number(23), "bill_id": BILL, "title": "Short title", "note": "short"},
        {"openstates_id": N(int=23), "bill_number": N(int=7), "title": "Short title", "note": "short"}),
    "opencivicdata_billversion": (
        {"id": number(24), "bill_id": BILL, "note": "Enrolled", "date": "2026-01", "classification": "enrolled", "extras": '{"a": 1}'},
        {"openstates_id": N(int=24), "bill_number": N(int=7), "note": "Enrolled", "date_printed": "2026-01", "classification": "enrolled", "extras": {"a": 1}}),
    "opencivicdata_billversionlink": (
        {"id": number(25), "version_id": number(24), "media_type": "text/html", "url": "https://example.org/v"},
        {"openstates_id": N(int=25), "version_number": N(int=24), "media_type": "text/html", "url": "https://example.org/v"}),
    "opencivicdata_billdocumentlink": (
        {"id": number(26), "document_id": number(27), "media_type": "application/pdf", "url": "https://example.org/d"},
        {"openstates_id": N(int=26), "document_number": N(int=27), "media_type": "application/pdf", "url": "https://example.org/d"}),
    "opencivicdata_relatedbill": (
        {"id": number(28), "bill_id": BILL, "identifier": "S 1", "legislative_session": "217", "relation_type": "companion", "related_bill_id": f"ocd-bill/{number(8)}"},
        {"openstates_id": N(int=28), "bill_number": N(int=7), "identifier": "S 1", "legislative_session": "217", "relation_type": "companion", "related_bill_number": N(int=8)}),
    "opencivicdata_billactionrelatedentity": (
        {"id": number(29), "action_id": number(30), "name": "Ann", "entity_type": "person", "organization_id": f"ocd-organization/{number(31)}", "person_id": ANN},
        {"openstates_id": N(int=29), "action_number": N(int=30), "name": "Ann", "entity_type": "person", "organization_ocd_id": f"ocd-organization/{number(31)}", "person_number": N(int=1)}),
}, "bill-texts": {
    "opencivicdata_searchablebill": (
        {"id": "5", "bill_id": BILL, "version_link_id": number(25), "all_titles": "Water", "raw_text": "Be it enacted", "is_error": "f", "search_vector": "'enact':3", "created_at": "2026-01-01 00:00:00+00"},
        {"text_number": 5, "bill_number": N(int=7), "version_link_number": N(int=25), "titles": "Water", "body": "Be it enacted", "is_error": False, "publisher_created_at": datetime(2026, 1, 1, tzinfo=UTC)}),
}, "events": {
    "opencivicdata_event": (
        {"id": MEETING, "jurisdiction_id": NJ, "name": "Health", "description": "Hearing", "classification": "committee-meeting", "start_date": "2026-01-02", "end_date": "2026-01-03",
         "all_day": "t", "status": "confirmed", "deleted": "f", "location_id": number(72), "dedupe_key": "k", "upstream_id": "u", "links": '[{"url": "l"}]', "sources": '[{"url": "s"}]',
         "extras": '{"a": 1}', "created_at": "2026-01-01 00:00:00+00", "updated_at": "2026-01-02 00:00:00+00"},
        {"event_number": N(int=70), "jurisdiction_ocd_id": NJ, "name": "Health", "description": "Hearing", "classification": "committee-meeting", "start_printed": "2026-01-02",
         "end_printed": "2026-01-03", "all_day": True, "status": "confirmed", "deleted": False, "location_number": N(int=72), "dedupe_key": "k", "upstream_id": "u", "links": [{"url": "l"}],
         "sources": [{"url": "s"}], "extras": {"a": 1}, "publisher_created_at": datetime(2026, 1, 1, tzinfo=UTC), "publisher_updated_at": datetime(2026, 1, 2, tzinfo=UTC)}),
    "opencivicdata_eventlocation": (
        {"id": number(72), "jurisdiction_id": NJ, "name": "Room 1", "url": "https://example.org/r", "coordinates": "c"},
        {"openstates_id": N(int=72), "jurisdiction_ocd_id": NJ, "name": "Room 1", "url": "https://example.org/r", "coordinates_printed": "c"}),
    "opencivicdata_eventagendaitem": (
        {"id": number(71), "event_id": MEETING, "order": "3", "description": "Bills", "classification": "{x}", "subjects": "{Health}", "notes": "{n}", "extras": '{"a": 1}'},
        {"openstates_id": N(int=71), "event_number": N(int=70), "position": 3, "description": "Bills", "classification": ["x"], "subjects": ["Health"], "notes": ["n"], "extras": {"a": 1}}),
    "opencivicdata_eventagendamedia": (
        {"id": number(73), "agenda_item_id": number(71), "offset": "60", "note": "video", "date": "2026", "classification": "x", "links": '[{"url": "m"}]'},
        {"openstates_id": N(int=73), "agenda_item_number": N(int=71), "offset_seconds": 60, "note": "video", "date_printed": "2026", "classification": "x", "links": [{"url": "m"}]}),
    "opencivicdata_eventdocument": (
        {"id": number(74), "event_id": MEETING, "note": "Agenda", "date": "2026", "classification": "agenda", "links": '[{"url": "d"}]'},
        {"openstates_id": N(int=74), "event_number": N(int=70), "note": "Agenda", "date_printed": "2026", "classification": "agenda", "links": [{"url": "d"}]}),
    "opencivicdata_eventmedia": (
        {"id": number(75), "event_id": MEETING, "offset": "30", "note": "audio", "date": "2026", "classification": "y", "links": '[{"url": "a"}]'},
        {"openstates_id": N(int=75), "event_number": N(int=70), "offset_seconds": 30, "note": "audio", "date_printed": "2026", "classification": "y", "links": [{"url": "a"}]}),
    "opencivicdata_eventparticipant": (
        {"id": number(76), "event_id": MEETING, "name": "Ann", "entity_type": "person", "note": "speaker", "organization_id": f"ocd-organization/{number(31)}", "person_id": ANN},
        {"openstates_id": N(int=76), "event_number": N(int=70), "name": "Ann", "entity_type": "person", "note": "speaker", "organization_ocd_id": f"ocd-organization/{number(31)}", "person_number": N(int=1)}),
    "opencivicdata_eventrelatedentity": (
        {"id": number(77), "agenda_item_id": number(71), "name": "A 1", "entity_type": "bill", "note": "consideration", "bill_id": BILL,
         "organization_id": f"ocd-organization/{number(31)}", "person_id": ANN, "vote_event_id": EVENT},
        {"openstates_id": N(int=77), "agenda_item_number": N(int=71), "name": "A 1", "entity_type": "bill", "note": "consideration", "bill_number": N(int=7),
         "organization_ocd_id": f"ocd-organization/{number(31)}", "person_number": N(int=1), "vote_event_number": N(int=9)}),
}}


@pytest.mark.db
@pytest.mark.parametrize("group", FILLED)
def test_every_column_of_every_table_holds_the_published_value(load: Files, group: str) -> None:
    load(group=group, m2026_07={source: [row] for source, (row, _) in FILLED[group].items()})
    for target, (source, values) in kept.KEPT[group].items():
        printed_row, stored = FILLED[group][source]
        assert set(printed_row) == set(FIELDS[source]), source
        assert list(stored) == list(values), target
        assert rows(f"SELECT {', '.join(values)} FROM core.{target}") == [tuple(stored.values())], target


@pytest.mark.db
def test_a_large_month_is_compared_by_whole_tables(load: Files) -> None:
    """A first, a later, a late and a replaced month of 40,000 rows. Compared row by row, one step alone took over a minute."""
    source, target = "opencivicdata_votesource", "openstates_vote_source"
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SET LOCAL statement_timeout = '10s'")
        loaded: list[str] = []
        for name, first, options in (("2026-07", 1, {}), ("2026-12", 5, {}), ("2026-10", 9, {}), ("2026-12", 13, {"repair": True, "replaced_file": True})):
            cur.execute(f"CREATE TEMP TABLE _os_{source} AS SELECT md5(i::text)::uuid::text AS id, 'ocd-vote/' || md5((i / 2)::text)::uuid AS vote_event_id, 'u' AS url, '' AS note "
                        "FROM generate_series(%s::int, 40000) i", (first,))
            assert kept._merge(cur, target, kept.KEPT["votes"][target], name, loaded, **options)["published"] == 40001 - first
            loaded.append(name)
        conn.rollback()






def text_month(**words: str) -> Rows:
    """``t7="..."`` is the text of bill 7; an empty one is a text that the publisher could not read."""
    return {"opencivicdata_searchablebill": [
        {"id": name[1:], "bill_id": f"ocd-bill/{number(int(name[1:]))}", "version_link_id": number(25), "all_titles": "Water", "raw_text": body, "is_error": "f" if body else "t",
         "search_vector": "", "created_at": "2026-07-01 00:00:00+00"} for name, body in words.items()]}


@pytest.mark.db
def test_the_wording_of_a_bill_is_stored_and_joined_with_our_bill(load: Files) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, ocd_id) VALUES ('nj', '217', 'a', '1', %s)", (f"ocd-bill/{number(7)}",))
    load(group="bill-records", m2026_07=records_month((7, "A 1", EARLY), (8, "A 2", EARLY)))
    long = "Be it enacted " * 5000
    report = load(group="bill-texts", m2026_07=text_month(t7=long, t8="", t9="No such bill"))
    assert report["linked"] == {"texts": 3, "with_words": 2, "unreadable": 1, "without_bill": report["linked"]["without_bill"]}
    assert rows("SELECT identifier, session, bill_id IS NOT NULL, body, is_error FROM core.openstates_bill_text_detail WHERE text_number = 7") == [("A 1", "217", True, long, False)]
    assert problems("openstates-bill-texts-complete") == [("texts without a bill", "1")]
    report = load(group="bill-texts", m2026_12=text_month(t7="Amended", t8="Read at last"))
    assert report["months"]["2026-12"]["openstates_bill_text"] == {"published": 2, "new": 0, "changed": 2, "gone": 1}
    assert rows("SELECT text_number, body, is_error, first_month, gone_month FROM core.openstates_bill_text ORDER BY 1") == [
        (7, "Amended", False, "2026-07", None), (8, "Read at last", False, "2026-07", None), (9, "No such bill", False, "2026-07", "2026-12")]
    assert problems("openstates-bill-texts-complete") == [] == [p for p in problems("openstates-bill-details-complete") if "text" in p[0]]
    with connect() as conn:
        conn.execute("DELETE FROM core.openstates_bill_text WHERE text_number = 8")
    assert problems("openstates-bill-texts-complete") == [("core.openstates_bill_text", "1 held, 2 published in 2026-12")]


def event_month(*bills: int, start: str = "2026-01-02T15:00:00+00:00") -> Rows:
    meeting, item = f"ocd-event/{number(70)}", number(71)
    stamp = "2026-07-01 00:00:00+00"
    return {
        "opencivicdata_event": [{"id": meeting, "jurisdiction_id": "ocd-jurisdiction/country:us/state:nj/government", "name": "Health", "description": "", "classification": "committee-meeting",
            "start_date": start, "end_date": "", "all_day": "f", "status": "confirmed", "deleted": "t", "location_id": number(72), "upstream_id": "", "links": "[]",
            "sources": '[{"url": "https://example.org"}]', "extras": "{}", "created_at": stamp, "updated_at": stamp}],
        "opencivicdata_eventlocation": [{"id": number(72), "jurisdiction_id": "ocd-jurisdiction/country:us/state:nj/government", "name": "Room 1", "url": ""}],
        "opencivicdata_eventagendaitem": [{"id": item, "event_id": meeting, "order": "0", "description": "Bills", "classification": "{}", "subjects": "{Health}", "notes": "{}", "extras": "{}"}],
        "opencivicdata_eventparticipant": [{"id": number(73), "event_id": meeting, "name": "Ann", "entity_type": "person", "note": "speaker"}],
        "opencivicdata_eventrelatedentity": [
            {"id": number(80 + n), "agenda_item_id": item, "name": f"A{n}", "entity_type": "bill", "note": "consideration"} | ({"bill_id": f"ocd-bill/{number(n)}"} if n else {}) for n in bills]}


@pytest.mark.db
def test_bills_on_an_agenda_are_joined_with_our_bill(load: Files) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO core.bill (jurisdiction, legislative_session, bill_type, bill_number, ocd_id) VALUES ('nj', '217', 'a', '1', %s)", (f"ocd-bill/{number(7)}",))
    load(group="bill-records", m2026_07=records_month((7, "A 1", EARLY)))
    report = load(group="events", m2026_07=event_month(0, 7, 8))
    assert report["linked"] == {"bills_on_agendas": 3, "only_in_print": 1, "without_bill": 1}
    assert rows("SELECT bill_printed, bill_id IS NOT NULL AS ours, starts_at IS NOT NULL AS timed, location, deleted, gone_month FROM core.openstates_event_bill ORDER BY 1") == [
        ("A0", False, True, "Room 1", True, None), ("A7", True, True, "Room 1", True, None), ("A8", False, True, "Room 1", True, None)]
    load(group="events", m2026_12=event_month(7, start="2026-01-02"))
    assert rows("SELECT bill_printed, start_printed, starts_at, gone_month FROM core.openstates_event_bill ORDER BY 1") == [
        ("A0", "2026-01-02", None, "2026-12"), ("A7", "2026-01-02", None, None), ("A8", "2026-01-02", None, "2026-12")]
    assert rows("SELECT subjects, classification FROM core.openstates_event_agenda_item") == [(["Health"], None)]
    assert problems("openstates-events-complete") == []
    with connect() as conn:
        conn.execute("DELETE FROM core.openstates_event_participant")
    assert problems("openstates-events-complete") == [("core.openstates_event_participant", "0 held, 1 published in 2026-12")]


def test_a_change_of_one_row_in_fifty_rebuilds_the_indexes() -> None:
    assert not kept._rebuilds(49_999, 100) and not kept._rebuilds(200_000, 13_300_000)
    assert kept._rebuilds(600_000, 13_300_000) and kept._rebuilds(1_000_000, 500_000_000)


@pytest.mark.db
def test_rows_that_only_went_away_count_as_changes(load: Files, monkeypatch: pytest.MonkeyPatch) -> None:
    """A month that lacks many rows and has nothing new drops the indexes too, and puts them back."""
    monkeypatch.setattr(kept, "MANY", 2)
    dropped: list[str] = []
    drop = kept._drop_indexes
    monkeypatch.setattr(kept, "_drop_indexes", lambda cur, target: dropped.append(target) or drop(cur, target))
    load(m2026_07=month(vote(1), vote(2), vote(3)))
    before = rows("SELECT indexdef FROM pg_indexes WHERE schemaname = 'core' AND tablename = 'openstates_vote' ORDER BY 1")
    dropped.clear()
    load(m2026_10=month(vote(1)))
    assert dropped == ["openstates_vote"]
    assert rows("SELECT count(*) FILTER (WHERE gone_month = '2026-10') AS gone, count(*) AS held FROM core.openstates_vote") == [(2, 3)]
    assert rows("SELECT indexdef FROM pg_indexes WHERE schemaname = 'core' AND tablename = 'openstates_vote' ORDER BY 1") == before




@pytest.mark.db
def test_a_removed_seat_and_the_last_values_of_a_body_are_kept(load: Files) -> None:
    """Rows with a number that is no UUID follow the same rules, and the load counts who is missing in the shared tables."""
    july = {source: [row] for source, (row, _) in FILLED["register"].items()}
    renamed = july["opencivicdata_organization"][0] | {"name": "General Assembly", "parent_id": "\\N"}
    done = load(group="register", m2026_07=july, m2026_12=july | {"opencivicdata_organization": [renamed], "opencivicdata_post": []})
    assert rows("SELECT name, parent_ocd_id, first_month, gone_month FROM core.openstates_organization") == [("General Assembly", None, "2026-07", None)]
    assert rows("SELECT post_ocd_id, first_month, gone_month FROM core.openstates_post") == [("ocd-post/1", "2026-07", "2026-12")]
    assert done["linked"] == {"people": 1, "people_not_in_core": 1, "organizations": 1, "organizations_not_in_core": 1}
    assert problems("openstates-register-complete") == []
    with connect() as conn:
        conn.execute("DELETE FROM core.openstates_person")
    assert problems("openstates-register-complete") == [("core.openstates_person", "0 held, 1 published in 2026-12")]
