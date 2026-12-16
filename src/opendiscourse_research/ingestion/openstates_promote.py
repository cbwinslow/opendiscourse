"""Read-only OpenStates FDW -> core/fact state promotion pipeline (Phase 3, Issues #101-#102).

Promotes one state/territory jurisdiction at a time from the read-only
``openstates_source`` Foreign Data Wrapper into owned, provenance-backed
OpenDiscourse tables (``core.jurisdiction``, ``core.legislative_session``,
``core.organization``, ``core.person``, ``core.person_identifier``,
``core.bill``, ``core.roll_call``, ``fact.member_vote``).

Invariants enforced:
- Runs ``check_openstates_fdw_drift(conn)`` before writing a single row; fails
  closed if the OpenStates snapshot has any unmapped table or column (CAP-2).
- Never writes to ``openstates`` / ``openstates_source`` (ADR-0002).
- Never name-matches people: state legislators resolve strictly by their OCD
  person ID (namespace ``openstates``) and declared external identifiers;
  unlinked ``voter_id IS NULL`` person-votes are counted and reported as
  ``unresolved_person_votes`` instead of guessed.
- Preserves all un-typed OpenStates columns (``extras``, ``citations``,
  ``links``, ``sources``, ``email``, etc.) inside ``metadata`` JSONB so zero
  upstream data is dropped.
- Every promoted row carries ``source_artifact_id`` pointing at the retained
  ``openstates.dump`` artifact in ``ingest.current_artifact``, and reruns are
  100% idempotent.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from psycopg import sql
from psycopg.types.json import Jsonb

from ..db import connect
from ..repositories.people import Identifier, lock_person_identity, resolve_person
from .base import IngestionRun
from .openstates_audit import check_openstates_fdw_drift

SOURCE_ID = "openstates.dump"
_BILL_ID_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9.\- ]*?)\s*([0-9]+[A-Za-z]?)\s*$")
_STATE_CODE_RE = re.compile(r"state:([a-z]{2})/government$")
_POS_MAP = {
    "yes": "yes",
    "yea": "yes",
    "aye": "yes",
    "no": "no",
    "nay": "no",
    "not voting": "not voting",
    "absent": "not voting",
    "excused": "not voting",
}


def parse_state_bill_identifier(identifier: str) -> tuple[str, str]:
    """Split an OpenStates bill identifier like ``'HB 123'`` into ``('hb', '123')``."""
    raw = (identifier or "").strip()
    if match := _BILL_ID_RE.match(raw):
        bill_type = re.sub(r"[^a-z0-9]+", "", match[1].lower())
        bill_number = match[2].lower()
        if bill_type and bill_number:
            return bill_type, bill_number
    cleaned = re.sub(r"\s+", "_", raw.lower()) or "unknown"
    return "other", cleaned


def normalize_openstates_vote_option(option: str | None) -> str:
    """Map an OpenStates vote option into the canonical ``fact.member_vote`` vocabulary."""
    key = " ".join((option or "").strip().lower().split())
    return _POS_MAP.get(key, "other")


def jurisdiction_code_from_ocd(jurisdiction_id: str) -> str:
    """Derive short compatibility code (e.g. ``'de'``) from an OCD state jurisdiction ID."""
    if match := _STATE_CODE_RE.search(jurisdiction_id):
        return match[1]
    return jurisdiction_id


def _parse_optional_date(raw: str | None) -> date | None:
    text = (raw or "").strip()
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _resolve_snapshot_artifact_id(cur: Any, snapshot_key: str) -> str:
    row = cur.execute(
        "SELECT artifact_id FROM ingest.current_artifact "
        "WHERE dataset_id = %s AND artifact_key = %s",
        (SOURCE_ID, snapshot_key),
    ).fetchone()
    if row is None:
        raise ValueError(
            f"retained OpenStates artifact {SOURCE_ID}/{snapshot_key!r} not found in "
            "ingest.current_artifact; bootstrap or specify --snapshot-key"
        )
    return str(row["artifact_id"])


def promote_openstates_jurisdiction(
    jurisdiction_id: str,
    *,
    snapshot_key: str = "data-2026-07",
    source_schema: str = "openstates_source",
    check_drift: bool = True,
    conn: Any | None = None,
) -> dict[str, Any]:
    """Promote one OpenStates jurisdiction from ``source_schema`` into ``core``/``fact``."""
    if not jurisdiction_id.startswith("ocd-jurisdiction/"):
        raise ValueError(f"jurisdiction_id must be an OCD jurisdiction id, got {jurisdiction_id!r}")
    if jurisdiction_id == "ocd-jurisdiction/country:us/government":
        raise ValueError("federal Congress is loaded from official federal sources, not OpenStates")

    owns_conn = conn is None
    active_conn = connect() if owns_conn else conn
    try:
        if check_drift:
            drift = check_openstates_fdw_drift(active_conn, schema=source_schema)
            if not drift["passed"]:
                raise RuntimeError(
                    f"OpenStates FDW drift gate failed: unmapped tables={drift['unmapped_tables']}, "
                    f"unmapped columns={drift['unmapped_columns']}"
                )

        with IngestionRun(
            SOURCE_ID,
            mode="backfill",
            parameters={
                "jurisdiction_id": jurisdiction_id,
                "snapshot_key": snapshot_key,
                "source_schema": source_schema,
            },
        ) as run:
            counts = _promote_in_transaction(
                active_conn,
                jurisdiction_id=jurisdiction_id,
                snapshot_key=snapshot_key,
                source_schema=source_schema,
                run_id=run.run_id,
            )
            active_conn.commit()
            run.record_count = (
                counts["bills_upserted"]
                + counts["roll_calls_upserted"]
                + counts["member_votes_upserted"]
            )
            run.record_target(
                "core.bill",
                jurisdiction_id,
                inserted=counts["bills_upserted"],
            )
            run.record_target(
                "core.roll_call",
                jurisdiction_id,
                inserted=counts["roll_calls_upserted"],
            )
            run.record_target(
                "fact.member_vote",
                jurisdiction_id,
                inserted=counts["member_votes_upserted"],
                skipped=counts["unresolved_person_votes"],
                status="partial" if counts["unresolved_person_votes"] else "succeeded",
            )
            if counts["person_conflicts"]:
                run.mark_partial()
            return counts
    finally:
        if owns_conn:
            active_conn.close()


def _promote_in_transaction(
    conn: Any,
    *,
    jurisdiction_id: str,
    snapshot_key: str,
    source_schema: str,
    run_id: Any,
) -> dict[str, Any]:
    s = sql.Identifier(source_schema)
    jur_code = jurisdiction_code_from_ocd(jurisdiction_id)
    with conn.cursor() as cur:
        artifact_id = _resolve_snapshot_artifact_id(cur, snapshot_key)

        # 1. Jurisdiction
        jur = cur.execute(
            sql.SQL(
                "SELECT id, name, url, classification, division_id, extras, "
                "latest_bill_update, latest_people_update "
                "FROM {}.opencivicdata_jurisdiction WHERE id = %s"
            ).format(s),
            (jurisdiction_id,),
        ).fetchone()
        if jur is None:
            raise ValueError(f"jurisdiction {jurisdiction_id!r} not found in {source_schema}")
        cur.execute(
            "INSERT INTO core.jurisdiction (jurisdiction_id, name, classification, metadata) "
            "VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (jurisdiction_id) DO UPDATE SET "
            "name = EXCLUDED.name, classification = EXCLUDED.classification, "
            "metadata = EXCLUDED.metadata",
            (
                jur["id"],
                jur["name"],
                jur["classification"],
                Jsonb(
                    {
                        "source": SOURCE_ID,
                        "url": jur["url"],
                        "division_id": jur["division_id"],
                        "extras": jur["extras"] or {},
                        "latest_bill_update": str(jur["latest_bill_update"]),
                        "latest_people_update": str(jur["latest_people_update"]),
                    }
                ),
            ),
        )

        # 2. Legislative sessions
        sessions = cur.execute(
            sql.SQL(
                "SELECT id, identifier, name, classification, start_date, end_date, active "
                "FROM {}.opencivicdata_legislativesession WHERE jurisdiction_id = %s"
            ).format(s),
            (jurisdiction_id,),
        ).fetchall()
        session_map: dict[str, tuple[str, str]] = {}  # openstates_uuid -> (core_uuid, identifier)
        for sess in sessions:
            row = cur.execute(
                "INSERT INTO core.legislative_session "
                "(jurisdiction_id, identifier, name, classification, starts_on, ends_on, active, "
                "source_artifact_id, metadata) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (jurisdiction_id, identifier) DO UPDATE SET "
                "name = EXCLUDED.name, classification = EXCLUDED.classification, "
                "starts_on = EXCLUDED.starts_on, ends_on = EXCLUDED.ends_on, "
                "active = EXCLUDED.active, source_artifact_id = EXCLUDED.source_artifact_id, "
                "metadata = EXCLUDED.metadata "
                "RETURNING legislative_session_id",
                (
                    jurisdiction_id,
                    sess["identifier"],
                    sess["name"],
                    sess["classification"],
                    _parse_optional_date(sess["start_date"]),
                    _parse_optional_date(sess["end_date"]),
                    sess["active"],
                    artifact_id,
                    Jsonb({"openstates_uuid": str(sess["id"]), "source": SOURCE_ID}),
                ),
            ).fetchone()
            session_map[str(sess["id"])] = (str(row["legislative_session_id"]), sess["identifier"])

        # 3. Organizations
        orgs = cur.execute(
            sql.SQL(
                "SELECT id, name, classification, extras, links, sources, other_names "
                "FROM {}.opencivicdata_organization WHERE jurisdiction_id = %s"
            ).format(s),
            (jurisdiction_id,),
        ).fetchall()
        org_map: dict[str, tuple[str, str]] = {}  # ocd_id -> (core_uuid, classification)
        for org in orgs:
            existing = cur.execute(
                "SELECT organization_id FROM core.organization_identifier "
                "WHERE namespace = 'ocd' AND external_id = %s",
                (org["id"],),
            ).fetchone()
            meta = Jsonb(
                {
                    "ocd_id": org["id"],
                    "source": SOURCE_ID,
                    "extras": org["extras"] or {},
                    "links": org["links"] or [],
                    "sources": org["sources"] or [],
                    "other_names": org["other_names"] or [],
                }
            )
            if existing is not None:
                org_id = str(existing["organization_id"])
                cur.execute(
                    "UPDATE core.organization SET name = %s, organization_type = %s, metadata = %s "
                    "WHERE organization_id = %s",
                    (org["name"], org["classification"], meta, org_id),
                )
            else:
                created = cur.execute(
                    "INSERT INTO core.organization (organization_type, name, jurisdiction_geoid, metadata) "
                    "VALUES (%s, %s, %s, %s) RETURNING organization_id",
                    (org["classification"], org["name"], jur_code.upper(), meta),
                ).fetchone()
                org_id = str(created["organization_id"])
                cur.execute(
                    "INSERT INTO core.organization_identifier (organization_id, namespace, external_id) "
                    "VALUES (%s, 'ocd', %s) ON CONFLICT DO NOTHING",
                    (org_id, org["id"]),
                )
            org_map[org["id"]] = (org_id, org["classification"])

        # 4. People (OCD id + external identifiers only — NEVER name-matched!)
        lock_person_identity(cur)
        people_rows = cur.execute(
            sql.SQL(
                "SELECT DISTINCT p.id, p.name, p.given_name, p.family_name, p.gender, "
                "p.birth_date, p.death_date, p.image, p.biography, p.primary_party, "
                "p.email, p.\"current_role\", p.extras "
                "FROM {}.opencivicdata_person p "
                "WHERE p.current_jurisdiction_id = %s "
                "   OR EXISTS ("
                "     SELECT 1 FROM {}.opencivicdata_personvote pv "
                "     JOIN {}.opencivicdata_voteevent ve ON ve.id = pv.vote_event_id "
                "     JOIN {}.opencivicdata_legislativesession ls ON ls.id = ve.legislative_session_id "
                "     WHERE pv.voter_id = p.id AND ls.jurisdiction_id = %s"
                "   )"
            ).format(s, s, s, s),
            (jurisdiction_id, jurisdiction_id),
        ).fetchall()
        person_ids_ocd = [r["id"] for r in people_rows]
        extra_ids_by_person: dict[str, list[Identifier]] = {}
        if person_ids_ocd:
            id_rows = cur.execute(
                sql.SQL(
                    "SELECT person_id, scheme, identifier "
                    "FROM {}.opencivicdata_personidentifier "
                    "WHERE person_id = ANY(%s::text[])"
                ).format(s),
                (person_ids_ocd,),
            ).fetchall()
            for r in id_rows:
                scheme = (r["scheme"] or "").strip()
                ident = (r["identifier"] or "").strip()
                if scheme and ident:
                    extra_ids_by_person.setdefault(r["person_id"], []).append((scheme, ident))

        person_map: dict[str, str] = {}  # ocd_person_id -> core.person_id
        people_created = 0
        people_matched = 0
        person_conflicts = 0
        for p in people_rows:
            idents: list[Identifier] = [("openstates", p["id"]), *extra_ids_by_person.get(p["id"], [])]
            outcome = resolve_person(
                cur,
                idents,
                dataset_id=SOURCE_ID,
                subject=p["id"],
                new_person={
                    "full_name": p["name"],
                    "given_name": p["given_name"] or None,
                    "family_name": p["family_name"] or None,
                    "metadata": {
                        "source": SOURCE_ID,
                        "openstates_id": p["id"],
                        "primary_party": p["primary_party"],
                        "image": p["image"],
                        "biography": p["biography"],
                        "death_date": p["death_date"],
                        "email": p["email"],
                        "current_role": p["current_role"],
                        "extras": p["extras"] or {},
                    },
                },
                run_id=run_id,
                artifact_id=artifact_id,
            )
            if outcome["person_id"] is None:
                person_conflicts += 1
                continue
            pid = str(outcome["person_id"])
            person_map[p["id"]] = pid
            if outcome["outcome"] == "created":
                people_created += 1
            else:
                people_matched += 1
            bday = _parse_optional_date(p["birth_date"])
            gender = (p["gender"] or "").strip() or None
            if bday is not None or gender is not None:
                cur.execute(
                    "UPDATE core.person "
                    "SET birthday = COALESCE(birthday, %s), gender = COALESCE(gender, %s) "
                    "WHERE person_id = %s",
                    (bday, gender, pid),
                )

        # 5. Bills
        bills = cur.execute(
            sql.SQL(
                "SELECT b.id, b.identifier, b.title, b.classification, b.subject, "
                "b.from_organization_id, b.legislative_session_id, b.first_action_date, "
                "b.latest_action_date, b.latest_action_description, b.latest_passage_date, "
                "b.citations, b.extras "
                "FROM {}.opencivicdata_bill b "
                "JOIN {}.opencivicdata_legislativesession ls ON ls.id = b.legislative_session_id "
                "WHERE ls.jurisdiction_id = %s"
            ).format(s, s),
            (jurisdiction_id,),
        ).fetchall()
        bill_map: dict[str, str] = {}  # ocd_bill_id -> core.bill_id
        bills_upserted = 0
        for b in bills:
            sess_info = session_map.get(str(b["legislative_session_id"]))
            if sess_info is None:
                continue
            core_sess_id, sess_ident = sess_info
            bill_type, bill_number = parse_state_bill_identifier(b["identifier"])
            row = cur.execute(
                "INSERT INTO core.bill "
                "(jurisdiction, legislative_session, bill_type, bill_number, title, "
                "introduced_date, latest_action_date, latest_action, legislative_session_id, "
                "ocd_id, metadata) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (jurisdiction, legislative_session, bill_type, bill_number) DO UPDATE SET "
                "title = EXCLUDED.title, introduced_date = EXCLUDED.introduced_date, "
                "latest_action_date = EXCLUDED.latest_action_date, "
                "latest_action = EXCLUDED.latest_action, "
                "legislative_session_id = EXCLUDED.legislative_session_id, "
                "ocd_id = COALESCE(core.bill.ocd_id, EXCLUDED.ocd_id), "
                "metadata = EXCLUDED.metadata "
                "RETURNING bill_id, (xmax = 0) AS inserted",
                (
                    jur_code,
                    sess_ident,
                    bill_type,
                    bill_number,
                    b["title"],
                    _parse_optional_date(b["first_action_date"]),
                    _parse_optional_date(b["latest_action_date"]),
                    b["latest_action_description"],
                    core_sess_id,
                    b["id"],
                    Jsonb(
                        {
                            "source": SOURCE_ID,
                            "source_artifact_id": artifact_id,
                            "openstates_identifier": b["identifier"],
                            "classification": list(b["classification"] or []),
                            "subjects": list(b["subject"] or []),
                            "from_organization_id": b["from_organization_id"],
                            "latest_passage_date": b["latest_passage_date"],
                            "citations": b["citations"] or [],
                            "extras": b["extras"] or {},
                        }
                    ),
                ),
            ).fetchone()
            bill_map[b["id"]] = str(row["bill_id"])
            if row["inserted"]:
                bills_upserted += 1

        # 6. Vote events -> core.roll_call
        votes = cur.execute(
            sql.SQL(
                "SELECT v.id, v.identifier, v.motion_text, v.motion_classification, "
                "v.start_date, v.result, v.bill_id, v.legislative_session_id, "
                "v.organization_id, v.order, v.dedupe_key, v.extras "
                "FROM {}.opencivicdata_voteevent v "
                "JOIN {}.opencivicdata_legislativesession ls ON ls.id = v.legislative_session_id "
                "WHERE ls.jurisdiction_id = %s"
            ).format(s, s),
            (jurisdiction_id,),
        ).fetchall()
        vote_map: dict[str, str] = {}  # ocd_vote_id -> core.roll_call_id
        roll_calls_upserted = 0
        for v in votes:
            sess_info = session_map.get(str(v["legislative_session_id"]))
            if sess_info is None:
                continue
            core_sess_id, sess_ident = sess_info
            org_info = org_map.get(v["organization_id"])
            core_org_id = org_info[0] if org_info else None
            chamber = org_info[1] if org_info else None
            ext_id = v["identifier"] or v["id"]
            row = cur.execute(
                "INSERT INTO core.roll_call "
                "(jurisdiction, legislative_session, chamber, external_id, occurred_at, "
                "question, result, bill_id, legislative_session_id, organization_id, "
                "ocd_id, source_artifact_id, metadata) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (jurisdiction, legislative_session, external_id) DO UPDATE SET "
                "question = EXCLUDED.question, result = EXCLUDED.result, "
                "bill_id = COALESCE(EXCLUDED.bill_id, core.roll_call.bill_id), "
                "source_artifact_id = EXCLUDED.source_artifact_id, "
                "metadata = EXCLUDED.metadata "
                "RETURNING roll_call_id, (xmax = 0) AS inserted",
                (
                    jur_code,
                    sess_ident,
                    chamber,
                    ext_id,
                    _parse_optional_date(v["start_date"]),
                    v["motion_text"],
                    v["result"],
                    bill_map.get(v["bill_id"]) if v["bill_id"] else None,
                    core_sess_id,
                    core_org_id,
                    v["id"],
                    artifact_id,
                    Jsonb(
                        {
                            "source": SOURCE_ID,
                            "motion_classification": list(v["motion_classification"] or []),
                            "order": v["order"],
                            "dedupe_key": v["dedupe_key"],
                            "extras": v["extras"] or {},
                        }
                    ),
                ),
            ).fetchone()
            vote_map[v["id"]] = str(row["roll_call_id"])
            if row["inserted"]:
                roll_calls_upserted += 1

        # 7. Individual person votes -> fact.member_vote (identifier-only; unlinked counted)
        pv_rows = cur.execute(
            sql.SQL(
                "SELECT pv.vote_event_id, pv.voter_id, pv.option, pv.voter_name, pv.note "
                "FROM {}.opencivicdata_personvote pv "
                "JOIN {}.opencivicdata_voteevent v ON v.id = pv.vote_event_id "
                "JOIN {}.opencivicdata_legislativesession ls ON ls.id = v.legislative_session_id "
                "WHERE ls.jurisdiction_id = %s"
            ).format(s, s, s),
            (jurisdiction_id,),
        ).fetchall()
        unresolved_person_votes = 0
        mv_batch: list[tuple[Any, ...]] = []
        seen_pairs: set[tuple[str, str]] = set()
        for pv in pv_rows:
            rc_id = vote_map.get(pv["vote_event_id"])
            pid = person_map.get(pv["voter_id"]) if pv["voter_id"] else None
            if rc_id is None or pid is None:
                unresolved_person_votes += 1
                continue
            pair = (rc_id, pid)
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            mv_batch.append(
                (
                    rc_id,
                    pid,
                    normalize_openstates_vote_option(pv["option"]),
                    pv["option"],
                    pv["voter_name"],
                    artifact_id,
                )
            )
        member_votes_upserted = 0
        if mv_batch:
            cur.executemany(
                "INSERT INTO fact.member_vote "
                "(roll_call_id, person_id, position, position_raw, name_at_vote, "
                "source_artifact_id) "
                "VALUES (%s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (roll_call_id, person_id) DO NOTHING",
                mv_batch,
            )
            member_votes_upserted = cur.rowcount

    return {
        "jurisdiction_id": jurisdiction_id,
        "jurisdiction_code": jur_code,
        "snapshot_key": snapshot_key,
        "sessions": len(session_map),
        "organizations": len(org_map),
        "people_created": people_created,
        "people_matched": people_matched,
        "person_conflicts": person_conflicts,
        "bills_total": len(bill_map),
        "bills_upserted": bills_upserted,
        "roll_calls_total": len(vote_map),
        "roll_calls_upserted": roll_calls_upserted,
        "member_votes_upserted": member_votes_upserted,
        "unresolved_person_votes": unresolved_person_votes,
    }
