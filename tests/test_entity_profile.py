"""Unit tests for the read-only entity profile lookup (Phase 8A)."""

from __future__ import annotations

from typing import Any

import pytest

from opendiscourse_research.entity_profile import (
    ORG_NAMESPACES,
    PERSON_NAMESPACES,
    build_profile,
    parse_entity_ref,
)


class _Cursor:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def fetchall(self) -> list[dict[str, Any]]:
        return self._rows

    def fetchone(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None


class _Conn:
    """Returns canned rows by matching a keyword in the SQL text."""

    def __init__(self, responses: dict[str, list[dict[str, Any]]]) -> None:
        self.responses = responses
        self.statements: list[tuple[str, tuple[Any, ...]]] = []

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> _Cursor:
        self.statements.append((sql, params))
        for key, rows in self.responses.items():
            if key in sql:
                return _Cursor(rows)
        return _Cursor([])


def test_parse_accepts_known_namespaces_only() -> None:
    assert parse_entity_ref("person", "bioguide:S000148") == ("bioguide", "S000148")
    assert parse_entity_ref("organization", "ein:123456789") == ("ein", "123456789")
    with pytest.raises(ValueError):
        parse_entity_ref("person", "name:Chuck Schumer")
    with pytest.raises(ValueError):
        parse_entity_ref("organization", "bioguide:S000148")
    with pytest.raises(ValueError):
        parse_entity_ref("person", "S000148")


def test_namespace_allowlists_are_identifier_namespaces() -> None:
    assert "name" not in PERSON_NAMESPACES | ORG_NAMESPACES


def test_unresolved_identifier_returns_explicit_unresolved_never_a_name_lookup() -> (
    None
):
    conn = _Conn({})
    profile = build_profile(conn, "person", "bioguide", "ZZZ")
    assert profile["status"] == "unresolved"
    assert profile["evidence"] == []
    assert all(
        "full_name" not in sql.lower().split("where")[-1] for sql, _ in conn.statements
    )


def test_resolved_profile_has_identifiers_evidence_and_coverage_notes() -> None:
    conn = _Conn(
        {
            "AS entity_id FROM core.organization_identifier": [
                {"organization_id": "o1"}
            ],
            "FROM core.organization o": [{"organization_id": "o1", "name": "Acme"}],
            "mart.mart_organization_evidence": [
                {
                    "domain": "federal_award",
                    "source_record_id": "A1",
                    "canonical_url": None,
                }
            ],
            "SELECT namespace, external_id": [
                {"namespace": "ein", "external_id": "123456789"}
            ],
        }
    )
    profile = build_profile(conn, "organization", "ein", "123456789")
    assert profile["status"] == "resolved"
    assert profile["entity"]["name"] == "Acme"
    assert profile["identifiers"] == [{"namespace": "ein", "external_id": "123456789"}]
    assert profile["evidence"][0]["domain"] == "federal_award"
    assert any("court" in note for note in profile["coverage_notes"])
