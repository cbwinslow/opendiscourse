"""The correction files are complete, and the tool that writes the list pairs records by number only."""

from __future__ import annotations

import csv
import importlib.util
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "inventory" / "corrections"
PERSON = re.compile(r"ocd-person/[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")

_spec = importlib.util.spec_from_file_location("find_merged_people", ROOT / "scripts" / "find_merged_people.py")
assert _spec and _spec.loader
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def _rows() -> list[dict[str, str]]:
    with (FOLDER / "openstates_joined_people.csv").open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_every_listed_pair_is_two_numbers_and_says_why_it_waits() -> None:
    rows = _rows()
    assert rows and len({row["joined_id"] for row in rows}) == len(rows)
    for row in rows:
        assert row["kept_id"] != row["joined_id"]
        assert row["status"] in {"confirmed", "review"}
        assert bool(row["reason"]) == (row["status"] == "review"), row
        if row["status"] == "confirmed":
            assert row["outside_source"].startswith("http"), row


def test_every_known_error_names_its_source_and_record() -> None:
    errors = yaml.safe_load((FOLDER / "known_errors.yaml").read_text(encoding="utf-8"))["errors"]
    datasets = (ROOT / "inventory" / "sources.yaml").read_text(encoding="utf-8")
    checks = {check["id"] for check in yaml.safe_load((ROOT / "inventory" / "checks.yaml").read_text())["checks"]}
    assert len({error["id"] for error in errors}) == len(errors)
    for error in errors:
        assert error["dataset"] in datasets, error["id"]
        assert error["published"] and error["correct"] and error["evidence"], error["id"]
        kind, _, name = str(error["record"]).partition(" ")
        assert PERSON.fullmatch(error["record"]) or (kind == "check" and name in checks), error["id"]


def test_a_pair_needs_one_file_with_both_numbers() -> None:
    person = {"state": "OH", "name": "Same Name", "ids": ["ocd-person/new", "ocd-person/old", "OHL000001"]}
    owners = {"ocd-person/new": {1}, "ocd-person/old": {2}, "ocd-person/other": {3}}
    assert tool.pairs_of(person, owners) == [("ocd-person/new", 1, "ocd-person/old", 2)]
    assert tool.pairs_of(person, {"ocd-person/new": {1}, "ocd-person/old": {1}}) == []  # already one person
    assert tool.pairs_of(person, {}) == []


def test_a_number_held_by_two_of_our_people_is_still_found() -> None:
    """Gary Daniels: the kept record lists the other's own number among its former ones."""
    person = {"state": "NH", "name": "Gary Daniels", "ids": ["ocd-person/new", "ocd-person/old"]}
    owners = {"ocd-person/new": {1}, "ocd-person/old": {1, 2}}
    assert tool.pairs_of(person, owners) == [("ocd-person/new", 1, "ocd-person/old", 2)]


def test_numbers_come_from_their_fields_not_from_other_text(tmp_path: Path) -> None:
    path = tmp_path / "data" / "oh" / "legislature" / "A.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        "id: ocd-person/one\nname: A Person\nother_identifiers:\n- scheme: openstates\n  identifier: ocd-person/two\n"
        "sources:\n- url: https://example.org/ocd-person/three\n"
    )
    assert tool.read_person(path) == {"state": "OH", "name": "A Person", "ids": ["ocd-person/one", "ocd-person/two"]}
