"""Reviewed same-person decisions and the merge that applies them (ADR-0005, Decision 1).

``inventory/identity_exceptions.yaml`` holds human decisions that no shared identifier
can make. A ``same_person`` entry names two identifiers, never a name. The ``confirmed`` rows of
``inventory/corrections/openstates_joined_people.csv`` count the same: there the publisher joined
the two records and a reviewer read another source (ADR 0018). Loaders read both
through :func:`linked_identifiers` so a rebuild in any order never creates the duplicate;
:func:`merge_person` (``research-db merge-people``) applies it to a warehouse that
already holds both people.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

EXCEPTIONS_PATH = Path(__file__).resolve().parents[2] / "inventory" / "identity_exceptions.yaml"

Identifier = tuple[str, str]


@dataclass(frozen=True)
class SamePerson:
    """One reviewed decision that ``duplicate`` and ``survivor`` are the same person."""

    id: str
    survivor: Identifier
    duplicate: Identifier


def _identifier(entry: dict[str, Any], key: str, exception_id: str) -> Identifier:
    value = entry.get(key) or {}
    namespace, external_id = value.get("namespace"), value.get("external_id")
    if not namespace or not external_id:
        raise ValueError(f"identity exception {exception_id}: {key} needs namespace and external_id")
    return str(namespace), str(external_id)


def load_same_person(path: Path | None = None) -> list[SamePerson]:
    """The ``same_person`` decisions, then the confirmed rows of the list beside them, if there is one.

    ``different_person`` entries are review records only: nothing merges without a ``same_person``
    entry, so nothing reads them. Read again only when a file changed: loaders ask once per person."""
    source = path or EXCEPTIONS_PATH
    joined = source.parent / "corrections" / "openstates_joined_people.csv"
    return list(_read_same_person(source, source.stat().st_mtime_ns, joined, joined.stat().st_mtime_ns if joined.exists() else 0))


def _number(value: str) -> Identifier:
    """OpenStates' present numbers start with ``ocd-person/``; older ones (``AKL000063``) do not."""
    return ("openstates" if value.startswith("ocd-person/") else "legacy_openstates", value)


@lru_cache(maxsize=4)
def _read_same_person(source: Path, _changed: int, joined: Path, joined_changed: int) -> tuple[SamePerson, ...]:
    document = yaml.safe_load(source.read_text()) or {}
    result = []
    for entry in document.get("exceptions") or []:
        if entry.get("decision") != "same_person":
            continue
        exception_id = str(entry.get("id") or "")
        if not exception_id:
            raise ValueError("identity exception without an id")
        survivor = _identifier(entry, "survivor", exception_id)
        duplicate = _identifier(entry, "duplicate", exception_id)
        if survivor == duplicate:
            raise ValueError(f"identity exception {exception_id}: survivor and duplicate are equal")
        result.append(SamePerson(exception_id, survivor, duplicate))
    if joined_changed:
        with joined.open(encoding="utf-8") as handle:
            result += [
                SamePerson(f"openstates-joined:{row['joined_id']}", _number(row["kept_id"]), _number(row["joined_id"]))
                for row in csv.DictReader(handle)
                if row["status"] == "confirmed"
            ]
    return tuple(result)


def linked_identifiers(
    identifiers: list[Identifier], exceptions: list[SamePerson] | None = None
) -> list[Identifier]:
    """The asserted identifiers plus the survivor of every reviewed duplicate among them."""
    exceptions = load_same_person() if exceptions is None else exceptions
    linked = list(dict.fromkeys(identifiers))
    grew = True
    while grew:  # follow chains: A is a duplicate of B, B of C
        grew = False
        for exception in exceptions:
            if exception.duplicate in linked and exception.survivor not in linked:
                linked.append(exception.survivor)
                grew = True
    return linked
