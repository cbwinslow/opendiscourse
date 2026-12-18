"""Read-only entity profile lookup over the identifier-keyed evidence marts.

Resolves a person or organization strictly through an official identifier in
``core.person_identifier`` / ``core.organization_identifier``. A display name is
never accepted: an unknown identifier returns an explicit ``unresolved`` result.
"""

from __future__ import annotations

from typing import Any, Protocol

PERSON_NAMESPACES = frozenset({"bioguide", "fec"})
ORG_NAMESPACES = frozenset({"ein", "uei", "senate_lda_registrant", "senate_lda_client"})

COVERAGE_NOTES = (
    "court cases (courtlistener.cases) not yet loaded",
    "floor speeches (govinfo.congressional_record) not yet loaded",
    "hearings (govinfo.hearings) loaded only as a bounded pilot; witnesses are unresolved strings",
)
PERSON_NOTES = (
    "House financial disclosures are not attached to people: no BioGuide bridge exists",
)

_ENTITY = {
    "person": {
        "namespaces": PERSON_NAMESPACES,
        "resolve": "SELECT person_id AS entity_id FROM core.person_identifier "
        "WHERE namespace = %s AND external_id = %s",
        "entity": "SELECT p.person_id AS entity_id, p.full_name AS name FROM core.person p "
        "WHERE p.person_id = %s",
        "identifiers": "SELECT namespace, external_id FROM core.person_identifier "
        "WHERE person_id = %s ORDER BY namespace, external_id",
        "evidence": "SELECT domain, source_record_id, occurred_at, title, role, amount, "
        "canonical_url, source_artifact_id, reliability_tier, metric_version "
        "FROM mart.mart_person_evidence WHERE person_id = %s "
        "ORDER BY occurred_at DESC NULLS LAST LIMIT %s",
    },
    "organization": {
        "namespaces": ORG_NAMESPACES,
        "resolve": "SELECT organization_id AS entity_id FROM core.organization_identifier "
        "WHERE namespace = %s AND external_id = %s",
        "entity": "SELECT o.organization_id AS entity_id, o.name FROM core.organization o "
        "WHERE o.organization_id = %s",
        "identifiers": "SELECT namespace, external_id FROM core.organization_identifier "
        "WHERE organization_id = %s ORDER BY namespace, external_id",
        "evidence": "SELECT domain, source_record_id, occurred_at, title, role, amount, "
        "canonical_url, source_artifact_id, reliability_tier, metric_version "
        "FROM mart.mart_organization_evidence WHERE organization_id = %s "
        "ORDER BY occurred_at DESC NULLS LAST LIMIT %s",
    },
}


class _Connection(Protocol):
    def execute(self, sql: str, params: tuple[Any, ...] = ...) -> Any: ...


def parse_entity_ref(kind: str, ref: str) -> tuple[str, str]:
    """Split ``namespace:external_id`` and require an allowlisted identifier namespace."""
    namespace, sep, external_id = ref.partition(":")
    allowed = _ENTITY[kind]["namespaces"]
    if not sep or not external_id or namespace not in allowed:
        raise ValueError(
            f"{kind} reference must be <namespace>:<id> with namespace in {sorted(allowed)}"
        )
    return namespace, external_id


def build_profile(
    conn: _Connection, kind: str, namespace: str, external_id: str, limit: int = 200
) -> dict[str, Any]:
    """Return entity, identifiers, dated evidence and coverage notes for one identifier."""
    sql = _ENTITY[kind]
    notes = list(COVERAGE_NOTES) + (list(PERSON_NOTES) if kind == "person" else [])
    row = conn.execute(sql["resolve"], (namespace, external_id)).fetchone()
    if row is None:
        return {
            "status": "unresolved",
            "requested": {"namespace": namespace, "external_id": external_id},
            "entity": None,
            "identifiers": [],
            "evidence": [],
            "coverage_notes": notes,
        }
    entity_id = next(iter(row.values()))
    entity = conn.execute(sql["entity"], (entity_id,)).fetchone()
    return {
        "status": "resolved",
        "requested": {"namespace": namespace, "external_id": external_id},
        "entity": entity,
        "identifiers": conn.execute(sql["identifiers"], (entity_id,)).fetchall(),
        "evidence": conn.execute(sql["evidence"], (entity_id, limit)).fetchall(),
        "coverage_notes": notes,
    }
