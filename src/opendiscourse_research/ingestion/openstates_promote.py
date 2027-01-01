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

import json
import re
from collections import Counter
from datetime import date
from typing import Any

from psycopg import sql
from psycopg.types.json import Jsonb

from ..db import connect
from ..repositories.people import Identifier, lock_person_identity, resolve_person
from .base import IngestionRun
from .openstates_audit import check_openstates_fdw_drift
from .openstates_restore import active_snapshot_key

SOURCE_ID = "openstates.dump"
_BILL_ID_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9.\- ]*?)\s*([0-9]+[A-Za-z]?)\s*$")
_STATE_CODE_RE = re.compile(r"(?:state|territory|district):([a-z]{2})/government$")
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


def _refuse_older_month(cur: Any, jurisdiction_id: str, snapshot_key: str) -> None:
    """Stop when a newer monthly file is loaded for this state: an older one would take its place."""
    jur_code = jurisdiction_code_from_ocd(jurisdiction_id)
    # The ledger names every finished load; a state's votes also show one that stopped before the ledger was written.
    row = cur.execute(
        "SELECT max(key) AS artifact_key FROM (SELECT parameters->>'snapshot_key' AS key FROM ingest.run "
        "WHERE dataset_id = %(source)s AND parameters->>'jurisdiction_id' = %(state)s AND status IN ('succeeded', 'partial') "
        "UNION ALL SELECT a.artifact_key AS key FROM ingest.artifact a WHERE a.dataset_id = %(source)s "
        "AND EXISTS (SELECT 1 FROM core.roll_call r WHERE r.jurisdiction = %(code)s AND r.source_artifact_id = a.artifact_id)) loaded "
        "WHERE key LIKE 'data-%%' AND key > %(key)s",
        {"source": SOURCE_ID, "state": jurisdiction_id, "code": jur_code, "key": snapshot_key},
    ).fetchone()
    if row["artifact_key"] is not None:
        raise ValueError(
            f"{jur_code} already holds the newer file {row['artifact_key']}; loading {snapshot_key} would put older rows in its place. "
            "Activate the newest file (research-db activate-openstates) and run this again."
        )


def _drop_older_copies(cur: Any, bill_ids: list[str], artifact_id: str, snapshot_key: str, *, one_state: bool = True) -> dict[str, int]:
    """Remove the actions, sponsors and paper links that earlier monthly files gave these bills.

    Each file repeats every bill in full and often under new record numbers, so rows of two files count twice.
    Bills that the new file no longer has keep their rows. Every version stays in the kept monthly files.
    """
    cur.execute("CREATE TEMP TABLE _os_now (bill_id uuid PRIMARY KEY) ON COMMIT DROP")
    with cur.copy("COPY _os_now (bill_id) FROM STDIN") as copy:
        for bill_id in sorted(set(bill_ids)):
            copy.write_row((bill_id,))
    cur.execute("ANALYZE _os_now")
    # For one state the planner still expects half of the table and would read 16 GB of actions; its bills are in the index.
    avoid = ("enable_seqscan", "enable_hashjoin", "enable_mergejoin") if one_state else ()
    for setting in avoid:
        cur.execute(sql.SQL("SET LOCAL {} = off").format(sql.Identifier(setting)))
    older = [
        row["artifact_id"]
        for row in cur.execute(
            "SELECT artifact_id FROM ingest.artifact WHERE dataset_id = %s AND artifact_key LIKE 'data-%%' AND artifact_key <= %s AND artifact_id <> %s",
            (SOURCE_ID, snapshot_key, artifact_id),
        ).fetchall()
    ]
    dropped = {}
    for table in ("bill_action", "bill_sponsorship"):
        cur.execute(
            sql.SQL("DELETE FROM core.{} t USING _os_now n WHERE t.bill_id = n.bill_id AND t.source_artifact_id = ANY(%s::uuid[])").format(sql.Identifier(table)),
            (older,),
        )
        dropped[f"{table}s_replaced"] = cur.rowcount
    # A paper keeps its record in core.document; only the link of a paper that the new file no longer lists goes.
    cur.execute(
        "DELETE FROM core.bill_document t USING _os_now n, core.document d WHERE t.bill_id = n.bill_id AND d.document_id = t.document_id "
        "AND d.document_type = 'openstates_bill_document' AND NOT EXISTS (SELECT 1 FROM _os_bdoc p WHERE p.bill_id = t.bill_id AND p.source_key = d.source_key)"
    )
    dropped["bill_documents_replaced"] = cur.rowcount
    for setting in avoid:
        cur.execute(sql.SQL("SET LOCAL {} = on").format(sql.Identifier(setting)))
    return dropped


def drop_older_openstates_months(*, snapshot_key: str | None = None, source_schema: str = "openstates_source", jurisdictions: list[str] | None = None) -> dict[str, Any]:
    """Remove the copies of earlier monthly files from states that are loaded from the newest one, without loading it again.

    Before a state's older rows go, every bill of the file must hold at least as many actions of that file as the file has,
    and a sponsor where the file has one. A state where that is not so, or that was not loaded from it, is left alone and named.
    All states are done together: reading each table once takes minutes, looking up 1.5 million bills one by one most of a day.
    """
    report: dict[str, Any] = {"left_alone": {}, "states": []}
    with connect() as conn, conn.cursor() as cur:
        key = snapshot_key or active_snapshot_key(conn)
        report["snapshot_key"] = key
        s = sql.Identifier(source_schema)
        artifact_id = _resolve_snapshot_artifact_id(cur, key)
        wanted = jurisdictions or list_openstates_jurisdictions(conn, source_schema=source_schema)
        loaded = {
            row["jurisdiction_id"]
            for row in cur.execute(
                "SELECT DISTINCT parameters->>'jurisdiction_id' AS jurisdiction_id FROM ingest.run WHERE dataset_id = %s AND parameters->>'snapshot_key' = %s AND status IN ('succeeded', 'partial')",
                (SOURCE_ID, key),
            ).fetchall()
        }
        for jid in wanted:
            _refuse_older_month(cur, jid, key)
            if jid not in loaded:
                report["left_alone"][jid] = f"not loaded from {key}"
        cur.execute("SET LOCAL work_mem = '256MB'")
        # A published bill belongs to ours by session, type and number, as in promotion: two published bills can be one of ours.
        published = cur.execute(
            sql.SQL(
                "SELECT b.id, b.identifier, l.identifier AS session, l.jurisdiction_id FROM {0}.opencivicdata_bill b "
                "JOIN {0}.opencivicdata_legislativesession l ON l.id = b.legislative_session_id WHERE l.jurisdiction_id = ANY(%s::text[])"
            ).format(s),
            ([jid for jid in wanted if jid in loaded],),
        ).fetchall()
        cur.execute("CREATE TEMP TABLE _os_told (id text PRIMARY KEY, jurisdiction_id text, code text, session text, bill_type text, bill_number text) ON COMMIT DROP")
        with cur.copy("COPY _os_told (id, jurisdiction_id, code, session, bill_type, bill_number) FROM STDIN") as copy:
            for bill in published:
                copy.write_row((bill["id"], bill["jurisdiction_id"], jurisdiction_code_from_ocd(bill["jurisdiction_id"]), bill["session"], *parse_state_bill_identifier(bill["identifier"])))
        # OFFSET 0 keeps the counting here. The provider's database would answer a grouped query row by row in index order: over 40 minutes instead of a few.
        for name, table in (("_os_told_actions", "opencivicdata_billaction"), ("_os_told_sponsors", "opencivicdata_billsponsorship")):
            cur.execute(sql.SQL("CREATE TEMP TABLE {} ON COMMIT DROP AS SELECT bill_id AS id, count(*) AS n FROM (SELECT bill_id FROM {}.{} OFFSET 0) t GROUP BY bill_id").format(sql.Identifier(name), s, sql.Identifier(table)))
        # Of a bill listed twice, a step printed under both is stored once: there the different steps count.
        listed_twice = [
            row["id"]
            for row in cur.execute(
                "SELECT id FROM (SELECT id, count(*) OVER (PARTITION BY code, session, bill_type, bill_number) AS times FROM _os_told) t WHERE times > 1"
            ).fetchall()
        ]
        steps = _fetch_by_ids(
            cur,
            sql.SQL(
                "SELECT bill_id, count(DISTINCT (date, description, organization_id)) AS n FROM {}.opencivicdata_billaction WHERE bill_id = ANY(%s::text[]) GROUP BY bill_id"
            ).format(s),
            listed_twice,
        )
        for row in steps:
            cur.execute("UPDATE _os_told_actions SET n = %s WHERE id = %s", (row["n"], row["bill_id"]))
        for name, table in (("_os_held_actions", "bill_action"), ("_os_held_sponsors", "bill_sponsorship")):
            cur.execute(sql.SQL("CREATE TEMP TABLE {} ON COMMIT DROP AS SELECT bill_id, count(*) AS n FROM core.{} WHERE source_artifact_id = %s GROUP BY bill_id").format(sql.Identifier(name), sql.Identifier(table)), (artifact_id,))
        for name in ("_os_told", "_os_told_actions", "_os_told_sponsors", "_os_held_actions", "_os_held_sponsors"):
            cur.execute(sql.SQL("ANALYZE {}").format(sql.Identifier(name)))
        cur.execute(
            "CREATE TEMP TABLE _os_state ON COMMIT DROP AS SELECT t.jurisdiction_id, t.id, b.bill_id, "
            "b.bill_id IS NULL OR (ts.n > 0 AND hs.n IS NULL) OR coalesce(ta.n, 0) > coalesce(ha.n, 0) AS short FROM _os_told t LEFT JOIN core.bill b "
            "ON b.jurisdiction = t.code AND b.legislative_session = t.session AND b.bill_type = t.bill_type AND b.bill_number = t.bill_number "
            "LEFT JOIN _os_told_actions ta ON ta.id = t.id LEFT JOIN _os_told_sponsors ts ON ts.id = t.id "
            "LEFT JOIN _os_held_actions ha ON ha.bill_id = b.bill_id LEFT JOIN _os_held_sponsors hs ON hs.bill_id = b.bill_id"
        )
        for row in cur.execute("SELECT jurisdiction_id, count(*) AS bills, count(*) FILTER (WHERE short) AS short FROM _os_state GROUP BY 1").fetchall():
            if row["short"]:
                report["left_alone"][row["jurisdiction_id"]] = f"{row['short']} of {row['bills']} bills do not hold all rows of {key}"
            else:
                report["states"].append(row["jurisdiction_id"])
        cur.execute("DELETE FROM _os_state WHERE NOT (jurisdiction_id = ANY(%s::text[]))", (report["states"],))
        cur.execute("ANALYZE _os_state")
        cur.execute(sql.SQL("CREATE TEMP TABLE _os_papers ON COMMIT DROP AS SELECT id::text AS source_key, bill_id AS id FROM {}.opencivicdata_billdocument").format(s))
        cur.execute("CREATE TEMP TABLE _os_bdoc ON COMMIT DROP AS SELECT b.bill_id, p.source_key FROM _os_papers p JOIN _os_state b USING (id)")
        cur.execute("ANALYZE _os_bdoc")
        bills = [str(row["bill_id"]) for row in cur.execute("SELECT DISTINCT bill_id FROM _os_state").fetchall()]
        report |= _drop_older_copies(cur, bills, artifact_id, key, one_state=False)
        conn.commit()
    report["states"].sort()
    return report


def promote_openstates_jurisdiction(
    jurisdiction_id: str,
    *,
    snapshot_key: str | None = None,
    source_schema: str = "openstates_source",
    check_drift: bool = True,
    conn: Any | None = None,
    replace: bool = True,
) -> dict[str, Any]:
    """Promote one OpenStates jurisdiction from ``source_schema`` into ``core``/``fact``."""
    if not jurisdiction_id.startswith("ocd-jurisdiction/"):
        raise ValueError(f"jurisdiction_id must be an OCD jurisdiction id, got {jurisdiction_id!r}")
    if jurisdiction_id == "ocd-jurisdiction/country:us/government":
        raise ValueError("federal Congress is loaded from official federal sources, not OpenStates")

    owns_conn = conn is None
    active_conn = connect() if owns_conn else conn
    try:
        snapshot_key = snapshot_key or active_snapshot_key(active_conn)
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
                # Loads before this did not note how many rows they read; the check leaves those out.
                "rows_counted": True,
            },
        ) as run:
            counts = _promote_in_transaction(
                active_conn,
                jurisdiction_id=jurisdiction_id,
                snapshot_key=snapshot_key,
                source_schema=source_schema,
                run_id=run.run_id,
                replace=replace,
            )
            active_conn.commit()
            run.record_count = (
                counts["bills_upserted"]
                + counts["bill_actions_upserted"]
                + counts["bill_sponsorships_upserted"]
                + counts["bill_documents_upserted"]
                + counts["posts_upserted"]
                + counts["divisions_upserted"]
                + counts["roll_calls_upserted"]
                + counts["member_votes_upserted"]
            )
            run.record_target(
                "core.division",
                jurisdiction_id,
                inserted=counts["divisions_upserted"],
            )
            run.record_target(
                "core.post",
                jurisdiction_id,
                inserted=counts["posts_upserted"],
            )
            run.record_target(
                "core.bill",
                jurisdiction_id,
                inserted=counts["bills_upserted"],
            )
            run.record_target(
                "core.bill_document",
                jurisdiction_id,
                inserted=counts["bill_documents_upserted"],
            )
            run.record_target(
                "core.bill_action",
                jurisdiction_id,
                inserted=counts["bill_actions_upserted"],
                parsed=counts["bill_actions_total"],
            )
            run.record_target(
                "core.bill_sponsorship",
                jurisdiction_id,
                inserted=counts["bill_sponsorships_upserted"],
                parsed=counts["bill_sponsorships_total"],
                skipped=counts["unresolved_person_sponsorships"],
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


def list_openstates_jurisdictions(
    conn: Any,
    *,
    source_schema: str = "openstates_source",
) -> list[str]:
    """Return U.S. state/territory/DC OCD jurisdiction IDs ordered by bill count ascending."""
    s = sql.Identifier(source_schema)
    rows = conn.execute(
        sql.SQL(
            "SELECT j.id "
            "FROM {}.opencivicdata_jurisdiction j "
            "LEFT JOIN {}.opencivicdata_legislativesession ls ON ls.jurisdiction_id = j.id "
            "LEFT JOIN {}.opencivicdata_bill b ON b.legislative_session_id = ls.id "
            "WHERE j.classification = 'state' "
            "  AND j.id LIKE %s "
            "  AND j.id <> 'ocd-jurisdiction/country:us/government' "
            "GROUP BY j.id "
            "ORDER BY count(b.id) ASC, j.id ASC"
        ).format(s, s, s),
        ("ocd-jurisdiction/country:us/%",),
    ).fetchall()
    return [str(r["id"]) for r in rows]


def promote_openstates_batch(
    jurisdictions: list[str] | None = None,
    *,
    all_states: bool = False,
    snapshot_key: str | None = None,
    source_schema: str = "openstates_source",
    limit: int | None = None,
    skip_existing: bool = False,
    check_drift: bool = True,
    conn: Any | None = None,
) -> dict[str, Any]:
    """Promote multiple OpenStates jurisdictions with per-state commits and one upfront drift gate."""
    if not all_states and not jurisdictions:
        raise ValueError("specify at least one jurisdiction or set all_states=True")
    if limit is not None and limit < 1:
        raise ValueError("limit must be >= 1")

    owns_conn = conn is None
    active_conn = connect() if owns_conn else conn
    try:
        snapshot_key = snapshot_key or active_snapshot_key(active_conn)
        if check_drift:
            drift = check_openstates_fdw_drift(active_conn, schema=source_schema)
            if not drift["passed"]:
                raise RuntimeError(
                    f"OpenStates FDW drift gate failed: unmapped tables={drift['unmapped_tables']}, "
                    f"unmapped columns={drift['unmapped_columns']}"
                )

        targets = (
            list_openstates_jurisdictions(active_conn, source_schema=source_schema)
            if all_states
            else list(jurisdictions or [])
        )
        skipped: list[str] = []
        if skip_existing:
            existing = {
                str(r["jurisdiction_id"])
                for r in active_conn.execute("SELECT jurisdiction_id FROM core.jurisdiction").fetchall()
            }
            filtered: list[str] = []
            for jid in targets:
                if jid in existing:
                    skipped.append(jid)
                else:
                    filtered.append(jid)
            targets = filtered

        if limit is not None:
            targets = targets[:limit]

        per_jurisdiction: list[dict[str, Any]] = []
        for jid in targets:
            per_jurisdiction.append(
                promote_openstates_jurisdiction(
                    jid,
                    snapshot_key=snapshot_key,
                    source_schema=source_schema,
                    check_drift=False,
                    conn=active_conn,
                    replace=not all_states,
                )
            )
        replaced: dict[str, Any] = {}
        if all_states and per_jurisdiction:
            replaced = drop_older_openstates_months(
                snapshot_key=snapshot_key, source_schema=source_schema, jurisdictions=[r["jurisdiction_id"] for r in per_jurisdiction]
            )
            if replaced["left_alone"]:
                raise RuntimeError(f"these states still hold rows of earlier monthly files: {replaced['left_alone']}. Load them again with --jurisdiction")

        return {
            "older_copies": replaced,
            "snapshot_key": snapshot_key,
            "promoted_count": len(per_jurisdiction),
            "skipped_count": len(skipped),
            "skipped_jurisdictions": skipped,
            "total_bills_upserted": sum(r["bills_upserted"] for r in per_jurisdiction),
            "total_divisions_upserted": sum(r["divisions_upserted"] for r in per_jurisdiction),
            "total_posts_upserted": sum(r["posts_upserted"] for r in per_jurisdiction),
            "total_bill_documents_upserted": sum(
                r["bill_documents_upserted"] for r in per_jurisdiction
            ),
            "total_bill_actions_upserted": sum(r["bill_actions_upserted"] for r in per_jurisdiction),
            "total_bill_sponsorships_upserted": sum(
                r["bill_sponsorships_upserted"] for r in per_jurisdiction
            ),
            "total_roll_calls_upserted": sum(r["roll_calls_upserted"] for r in per_jurisdiction),
            "total_member_votes_upserted": sum(
                r["member_votes_upserted"] for r in per_jurisdiction
            ),
            "total_person_conflicts": sum(r["person_conflicts"] for r in per_jurisdiction),
            "per_jurisdiction": per_jurisdiction,
        }
    finally:
        if owns_conn:
            active_conn.close()


def _fetch_by_ids(
    cur: Any,
    query: sql.Composable,
    ids: list[Any],
    *,
    chunk_size: int = 2000,
) -> list[Any]:
    """Fetch rows from an FDW table using chunked ``= ANY(%s)`` index lookups."""
    if not ids:
        return []
    out: list[Any] = []
    for i in range(0, len(ids), chunk_size):
        out.extend(cur.execute(query, (ids[i : i + chunk_size],)).fetchall())
    return out


def _promote_in_transaction(
    conn: Any,
    *,
    jurisdiction_id: str,
    snapshot_key: str,
    source_schema: str,
    run_id: Any,
    replace: bool = True,
) -> dict[str, Any]:
    s = sql.Identifier(source_schema)
    jur_code = jurisdiction_code_from_ocd(jurisdiction_id)
    with conn.cursor() as cur:
        artifact_id = _resolve_snapshot_artifact_id(cur, snapshot_key)
        _refuse_older_month(cur, jurisdiction_id, snapshot_key)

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
        session_uuids: list[str] = []
        for sess in sessions:
            session_uuids.append(str(sess["id"]))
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

        # 3b. Posts & Divisions -> core.division + core.post
        post_rows = _fetch_by_ids(
            cur,
            sql.SQL(
                "SELECT id, label, role, division_id, organization_id, "
                "maximum_memberships, extras "
                "FROM {}.opencivicdata_post "
                "WHERE organization_id = ANY(%s::text[])"
            ).format(s),
            list(org_map.keys()),
        )
        needed_div_ids = sorted(
            {d for d in [jur["division_id"], *(p["division_id"] for p in post_rows)] if d}
        )
        div_rows = _fetch_by_ids(
            cur,
            sql.SQL(
                "SELECT id, name, country, subtype1, subid1, subtype2, subid2, redirect_id "
                "FROM {}.opencivicdata_division "
                "WHERE id = ANY(%s::text[])"
            ).format(s),
            needed_div_ids,
        )
        division_map: dict[str, str] = {}
        divisions_upserted = 0
        for d in div_rows:
            classification = (d["subtype2"] or d["subtype1"] or "political_division").strip()
            row = cur.execute(
                "INSERT INTO core.division "
                "(ocd_division_id, label, classification, source_artifact_id, metadata) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (ocd_division_id) WHERE ocd_division_id IS NOT NULL DO UPDATE SET "
                "label = EXCLUDED.label, classification = EXCLUDED.classification, "
                "source_artifact_id = EXCLUDED.source_artifact_id, metadata = EXCLUDED.metadata "
                "RETURNING division_id, (xmax = 0) AS inserted",
                (
                    d["id"],
                    d["name"] or d["id"],
                    classification,
                    artifact_id,
                    Jsonb(
                        {
                            "source": SOURCE_ID,
                            "country": d["country"],
                            "subtype1": d["subtype1"],
                            "subid1": d["subid1"],
                            "subtype2": d["subtype2"],
                            "subid2": d["subid2"],
                            "redirect_id": d["redirect_id"],
                        }
                    ),
                ),
            ).fetchone()
            division_map[d["id"]] = str(row["division_id"])
            if row["inserted"]:
                divisions_upserted += 1

        posts_upserted = 0
        for post in post_rows:
            org_info = org_map.get(post["organization_id"])
            if org_info is None:
                continue
            core_org_id = org_info[0]
            core_div_id = division_map.get(post["division_id"]) if post["division_id"] else None
            row = cur.execute(
                "INSERT INTO core.post "
                "(organization_id, division_id, ocd_id, label, role, source_artifact_id, metadata) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (ocd_id) WHERE ocd_id IS NOT NULL DO NOTHING "
                "RETURNING post_id",
                (
                    core_org_id,
                    core_div_id,
                    post["id"],
                    post["label"] or post["id"],
                    post["role"] or None,
                    artifact_id,
                    Jsonb(
                        {
                            "source": SOURCE_ID,
                            "maximum_memberships": post["maximum_memberships"],
                            "extras": post["extras"] or {},
                        }
                    ),
                ),
            ).fetchone()
            if row is not None:
                posts_upserted += 1

        # 4. Bills (indexed by legislative_session_id)
        bills = _fetch_by_ids(
            cur,
            sql.SQL(
                "SELECT id, identifier, title, classification, subject, "
                "from_organization_id, legislative_session_id, first_action_date, "
                "latest_action_date, latest_action_description, latest_passage_date, "
                "citations, extras "
                "FROM {}.opencivicdata_bill "
                "WHERE legislative_session_id = ANY(%s::uuid[])"
            ).format(s),
            session_uuids,
        )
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

        # 5. Vote events -> core.roll_call (indexed by legislative_session_id)
        votes = _fetch_by_ids(
            cur,
            sql.SQL(
                "SELECT id, identifier, motion_text, motion_classification, "
                "start_date, result, bill_id, legislative_session_id, "
                "organization_id, \"order\", dedupe_key, extras "
                "FROM {}.opencivicdata_voteevent "
                "WHERE legislative_session_id = ANY(%s::uuid[])"
            ).format(s),
            session_uuids,
        )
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
            # Always key external_id on the globally unique OpenStates vote UUID
            # (v["id"]) because some state scrapers (e.g. Utah) reuse short
            # non-unique v["identifier"] labels across roll calls in one session.
            ext_id = v["id"]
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
                            "identifier": v["identifier"],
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

        # 6. Pre-fetch person votes and sponsorships via indexed FK lookups so People can be resolved once
        ocd_bill_ids = list(bill_map.keys())
        ocd_vote_ids = list(vote_map.keys())
        pv_rows = _fetch_by_ids(
            cur,
            sql.SQL(
                "SELECT vote_event_id, voter_id, option, voter_name, note "
                "FROM {}.opencivicdata_personvote "
                "WHERE vote_event_id = ANY(%s::text[])"
            ).format(s),
            ocd_vote_ids,
        )
        bs_rows = _fetch_by_ids(
            cur,
            sql.SQL(
                "SELECT id, bill_id, name, entity_type, \"primary\", "
                "classification, organization_id, person_id "
                "FROM {}.opencivicdata_billsponsorship "
                "WHERE bill_id = ANY(%s::text[])"
            ).format(s),
            ocd_bill_ids,
        )
        bs_rows.sort(key=lambda r: (r["bill_id"], str(r["id"])))

        # 7. People (OCD id + external identifiers only — NEVER name-matched!)
        lock_person_identity(cur)
        person_select = (
            "SELECT id, name, given_name, family_name, gender, "
            "birth_date, death_date, image, biography, primary_party, "
            "email, \"current_role\", extras "
            "FROM {}.opencivicdata_person "
        )
        people_by_ocd: dict[str, Any] = {}
        for row in cur.execute(
            sql.SQL(person_select + "WHERE current_jurisdiction_id = %s").format(s),
            (jurisdiction_id,),
        ).fetchall():
            people_by_ocd[row["id"]] = row
        referenced_person_ids = sorted(
            (
                {pv["voter_id"] for pv in pv_rows if pv["voter_id"]}
                | {bs["person_id"] for bs in bs_rows if bs["person_id"]}
            )
            - set(people_by_ocd.keys())
        )
        for row in _fetch_by_ids(
            cur,
            sql.SQL(person_select + "WHERE id = ANY(%s::text[])").format(s),
            referenced_person_ids,
        ):
            people_by_ocd[row["id"]] = row
        people_rows = list(people_by_ocd.values())
        person_ids_ocd = list(people_by_ocd.keys())
        extra_ids_by_person: dict[str, list[Identifier]] = {}
        if person_ids_ocd:
            id_rows = _fetch_by_ids(
                cur,
                sql.SQL(
                    "SELECT person_id, scheme, identifier "
                    "FROM {}.opencivicdata_personidentifier "
                    "WHERE person_id = ANY(%s::text[])"
                ).format(s),
                person_ids_ocd,
            )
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

        # 8. Individual person votes -> fact.member_vote (identifier-only; unlinked counted)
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
            cur.execute(
                "CREATE TEMP TABLE _os_mv ("
                "roll_call_id uuid, person_id uuid, position text, position_raw text, "
                "name_at_vote text, source_artifact_id uuid) ON COMMIT DROP"
            )
            with cur.copy(
                "COPY _os_mv (roll_call_id, person_id, position, position_raw, "
                "name_at_vote, source_artifact_id) FROM STDIN"
            ) as copy:
                for mv_row in mv_batch:
                    copy.write_row(mv_row)
            cur.execute(
                "INSERT INTO fact.member_vote "
                "(roll_call_id, person_id, position, position_raw, name_at_vote, "
                "source_artifact_id) "
                "SELECT roll_call_id, person_id, position, position_raw, name_at_vote, "
                "source_artifact_id FROM _os_mv "
                "ON CONFLICT (roll_call_id, person_id) DO NOTHING"
            )
            member_votes_upserted = cur.rowcount

        # A bill that the publisher lists twice gets fewer rows than there are records, so a second reading of the file writes it anew.
        times_listed = Counter(bill_map.values())
        for table in ("bill_action", "bill_sponsorship"):
            cur.execute(
                sql.SQL("DELETE FROM core.{} WHERE bill_id = ANY(%s::uuid[]) AND source_artifact_id = %s").format(sql.Identifier(table)),
                ([bill_id for bill_id, times in times_listed.items() if times > 1], artifact_id),
            )

        # 9. Bill actions -> core.bill_action (preserves Governor signings, vetoes, overrides)
        ba_rows = _fetch_by_ids(
            cur,
            sql.SQL(
                "SELECT id, bill_id, date, description, classification, "
                "\"order\", organization_id "
                "FROM {}.opencivicdata_billaction "
                "WHERE bill_id = ANY(%s::text[])"
            ).format(s),
            ocd_bill_ids,
        )
        ba_rows.sort(key=lambda r: (r["bill_id"], r["order"], r["date"] or "", str(r["id"])))
        ba_batch: list[tuple[Any, ...]] = []
        ordinal_by_bill: dict[str, int] = {}
        # The publisher lists some bills twice ("HJR CA3", "HJRCA 3"): both are one bill here, so a step printed under both is stored once.
        step_of: dict[tuple[Any, ...], str] = {}
        twice_listed = 0
        for ba in ba_rows:
            core_bill_id = bill_map.get(ba["bill_id"])
            if core_bill_id is None:
                continue
            step = (core_bill_id, ba["date"], ba["description"], ba["organization_id"])
            if step_of.setdefault(step, ba["bill_id"]) != ba["bill_id"]:
                twice_listed += 1
                continue
            ordinal = ordinal_by_bill.get(core_bill_id, 0) + 1
            ordinal_by_bill[core_bill_id] = ordinal
            ba_batch.append(
                (
                    core_bill_id,
                    _parse_optional_date(ba["date"]),
                    ba["description"],
                    list(ba["classification"] or []),
                    artifact_id,
                    "opencivicdata_billaction",
                    ordinal,
                    json.dumps(
                        {
                            "source": SOURCE_ID,
                            "openstates_id": str(ba["id"]),
                            "organization_id": ba["organization_id"],
                            "order": ba["order"],
                            "date_raw": ba["date"],
                        }
                    ),
                )
            )
        bill_actions_upserted = 0
        if ba_batch:
            cur.execute(
                "CREATE TEMP TABLE _os_ba ("
                "bill_id uuid, action_date timestamptz, description text, "
                "classification text[], source_artifact_id uuid, source_member text, "
                "source_ordinal int, metadata jsonb) ON COMMIT DROP"
            )
            with cur.copy(
                "COPY _os_ba (bill_id, action_date, description, classification, "
                "source_artifact_id, source_member, source_ordinal, metadata) FROM STDIN"
            ) as copy:
                for ba_row in ba_batch:
                    copy.write_row(ba_row)
            cur.execute(
                "INSERT INTO core.bill_action "
                "(bill_id, action_date, description, classification, source_artifact_id, "
                "source_member, source_ordinal, metadata) "
                "SELECT bill_id, action_date, description, classification, source_artifact_id, "
                "source_member, source_ordinal, metadata FROM _os_ba "
                "ON CONFLICT (bill_id, source_artifact_id, source_member, source_ordinal) "
                "WHERE source_artifact_id IS NOT NULL DO NOTHING"
            )
            bill_actions_upserted = cur.rowcount

        # 10. Bill sponsorships -> core.bill_sponsorship (identifier-only; unlinked preserved with NULL person_id)
        bs_batch: list[tuple[Any, ...]] = []
        seen_sponsorships: set[tuple[str, str, str, str]] = set()
        name_of: dict[tuple[Any, ...], str] = {}
        unresolved_person_sponsorships = 0
        organization_sponsorships = 0
        for bs in bs_rows:
            core_bill_id = bill_map.get(bs["bill_id"])
            if core_bill_id is None:
                continue
            role = "sponsor" if bs["primary"] else "cosponsor"
            pid = person_map.get(bs["person_id"]) if bs["person_id"] else None
            if pid is not None:
                ns = "openstates"
                ext_id = bs["person_id"]
            elif bs["entity_type"] == "organization" or bs["organization_id"]:
                organization_sponsorships += 1
                ns = "openstates_org"
                ext_id = bs["organization_id"] or str(bs["id"])
            else:
                unresolved_person_sponsorships += 1
                ns = "openstates_unlinked"
                ext_id = str(bs["id"])
            if name_of.setdefault((core_bill_id, role, bs["name"], bs["person_id"], bs["organization_id"]), bs["bill_id"]) != bs["bill_id"]:
                twice_listed += 1
                continue
            dedupe = (core_bill_id, ns, ext_id, role)
            if dedupe in seen_sponsorships:
                continue
            seen_sponsorships.add(dedupe)
            bs_batch.append(
                (
                    core_bill_id,
                    pid,
                    ns,
                    ext_id,
                    role,
                    artifact_id,
                    "opencivicdata_billsponsorship",
                    json.dumps(
                        {
                            "source": SOURCE_ID,
                            "openstates_id": str(bs["id"]),
                            "name": bs["name"],
                            "entity_type": bs["entity_type"],
                            "classification": bs["classification"],
                            "organization_id": bs["organization_id"],
                        }
                    ),
                )
            )
        bill_sponsorships_upserted = 0
        sponsorships_rekeyed = 0
        if bs_batch:
            cur.execute(
                "CREATE TEMP TABLE _os_bs ("
                "bill_id uuid, person_id uuid, member_namespace text, "
                "member_external_id text, role text, source_artifact_id uuid, "
                "source_member text, metadata jsonb) ON COMMIT DROP"
            )
            with cur.copy(
                "COPY _os_bs (bill_id, person_id, member_namespace, member_external_id, "
                "role, source_artifact_id, source_member, metadata) FROM STDIN"
            ) as copy:
                for bs_row in bs_batch:
                    copy.write_row(bs_row)
            # A sponsor is keyed by person once linked and by record number before, so a person resolved since the last reading of this
            # file would stand twice. The batch holds every sponsor of these bills: what it does not name is an entry of that earlier reading.
            cur.execute("ANALYZE _os_bs")
            cur.execute(
                "DELETE FROM core.bill_sponsorship h "
                "WHERE h.bill_id IN (SELECT bill_id FROM _os_bs) AND h.source_artifact_id = %s "
                "AND h.source_member = 'opencivicdata_billsponsorship' "
                "AND NOT EXISTS (SELECT 1 FROM _os_bs n WHERE n.bill_id = h.bill_id "
                "AND n.member_namespace = h.member_namespace AND n.member_external_id = h.member_external_id AND n.role = h.role)",
                (artifact_id,),
            )
            sponsorships_rekeyed = cur.rowcount
            cur.execute(
                "INSERT INTO core.bill_sponsorship "
                "(bill_id, person_id, member_namespace, member_external_id, role, "
                "source_artifact_id, source_member, metadata) "
                "SELECT bill_id, person_id, member_namespace, member_external_id, role, "
                "source_artifact_id, source_member, metadata FROM _os_bs "
                "ON CONFLICT (bill_id, member_namespace, member_external_id, role, "
                "source_artifact_id, source_member) DO NOTHING"
            )
            bill_sponsorships_upserted = cur.rowcount

        # 11. Bill documents -> core.document + core.bill_document (COPY temp tables)
        bd_rows = _fetch_by_ids(
            cur,
            sql.SQL(
                "SELECT id, bill_id, note, date, classification, extras "
                "FROM {}.opencivicdata_billdocument "
                "WHERE bill_id = ANY(%s::text[])"
            ).format(s),
            ocd_bill_ids,
        )
        doc_batch: list[tuple[Any, ...]] = []
        bdoc_batch: list[tuple[Any, ...]] = []
        for bd in bd_rows:
            core_bill_id = bill_map.get(bd["bill_id"])
            if core_bill_id is None:
                continue
            source_key = str(bd["id"])
            relation = (bd["classification"] or "").strip() or "document"
            doc_batch.append(
                (
                    "openstates_bill_document",
                    source_key,
                    bd["note"] or source_key,
                    _parse_optional_date(bd["date"]),
                    artifact_id,
                    "opencivicdata_billdocument",
                    json.dumps(
                        {
                            "source": SOURCE_ID,
                            "openstates_id": source_key,
                            "classification": bd["classification"],
                            "date_raw": bd["date"],
                            "extras": bd["extras"] or {},
                        }
                    ),
                )
            )
            bdoc_batch.append((core_bill_id, source_key, relation))
        bill_documents_upserted = 0
        cur.execute("CREATE TEMP TABLE _os_bdoc (bill_id uuid, source_key text, relation text) ON COMMIT DROP")
        cur.execute("CREATE INDEX ON _os_bdoc (bill_id, source_key)")
        if doc_batch:
            cur.execute(
                "CREATE TEMP TABLE _os_doc ("
                "document_type text, source_key text, title text, published_at timestamptz, "
                "artifact_id uuid, source_member text, metadata jsonb) ON COMMIT DROP"
            )
            with cur.copy(
                "COPY _os_doc (document_type, source_key, title, published_at, "
                "artifact_id, source_member, metadata) FROM STDIN"
            ) as copy:
                for d_row in doc_batch:
                    copy.write_row(d_row)
            cur.execute(
                "INSERT INTO core.document "
                "(document_type, source_key, title, published_at, artifact_id, "
                "source_member, metadata) "
                "SELECT document_type, source_key, title, published_at, artifact_id, "
                "source_member, metadata FROM _os_doc "
                "ON CONFLICT (document_type, source_key) DO NOTHING"
            )
            with cur.copy("COPY _os_bdoc (bill_id, source_key, relation) FROM STDIN") as copy:
                for bd_row in bdoc_batch:
                    copy.write_row(bd_row)
            cur.execute(
                "INSERT INTO core.bill_document (bill_id, document_id, relation) "
                "SELECT t.bill_id, d.document_id, t.relation "
                "FROM _os_bdoc t "
                "JOIN core.document d "
                "  ON d.document_type = 'openstates_bill_document' "
                " AND d.source_key = t.source_key "
                "ON CONFLICT (bill_id, document_id, relation) DO NOTHING"
            )
            bill_documents_upserted = cur.rowcount

        # 12. The rows of earlier monthly files make place for those of this one, in the same transaction (for all states together: at the end).
        replaced = _drop_older_copies(cur, list(bill_map.values()), artifact_id, snapshot_key) if replace else {}

    return {
        **replaced,
        "listed_twice_by_publisher": twice_listed,
        "jurisdiction_id": jurisdiction_id,
        "jurisdiction_code": jur_code,
        "snapshot_key": snapshot_key,
        "sessions": len(session_map),
        "organizations": len(org_map),
        "divisions_total": len(division_map),
        "divisions_upserted": divisions_upserted,
        "posts_total": len(post_rows),
        "posts_upserted": posts_upserted,
        "people_created": people_created,
        "people_matched": people_matched,
        "person_conflicts": person_conflicts,
        "bills_total": len(bill_map),
        "bills_upserted": bills_upserted,
        "bill_documents_total": len(bdoc_batch),
        "bill_documents_upserted": bill_documents_upserted,
        "bill_actions_total": len(ba_batch),
        "bill_actions_upserted": bill_actions_upserted,
        "bill_sponsorships_total": len(bs_batch),
        "bill_sponsorships_upserted": bill_sponsorships_upserted,
        "bill_sponsorships_rekeyed": sponsorships_rekeyed,
        "unresolved_person_sponsorships": unresolved_person_sponsorships,
        "organization_sponsorships": organization_sponsorships,
        "roll_calls_total": len(vote_map),
        "roll_calls_upserted": roll_calls_upserted,
        "member_votes_upserted": member_votes_upserted,
        "unresolved_person_votes": unresolved_person_votes,
    }


def backfill_openstates_auxiliary_tables(
    *,
    snapshot_key: str | None = None,
    source_schema: str = "openstates_source",
    check_drift: bool = True,
    conn: Any | None = None,
) -> dict[str, Any]:
    """Fast nationwide backfill of ``core.division``, ``core.post``, and ``core.bill_document``.

    Joins ``source_schema`` directly against already-promoted ``core.organization_identifier``
    and ``core.bill`` rows so all 56 jurisdictions backfill in one pass without re-scanning
    ``opencivicdata_personvote``.
    """
    s = sql.Identifier(source_schema)
    owns_conn = conn is None
    active_conn = connect() if owns_conn else conn
    try:
        snapshot_key = snapshot_key or active_snapshot_key(active_conn)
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
            parameters={"scope": "auxiliary_tables", "snapshot_key": snapshot_key},
        ) as run:
            with active_conn.cursor() as cur:
                artifact_id = _resolve_snapshot_artifact_id(cur, snapshot_key)
                # 1. Divisions referenced by promoted jurisdictions or posts
                cur.execute(
                    sql.SQL(
                        "INSERT INTO core.division "
                        "(ocd_division_id, label, classification, source_artifact_id, metadata) "
                        "SELECT DISTINCT d.id, COALESCE(NULLIF(d.name, ''), d.id), "
                        "COALESCE(NULLIF(d.subtype2, ''), NULLIF(d.subtype1, ''), 'political_division'), "
                        "%s::uuid, "
                        "jsonb_build_object("
                        "  'source', %s::text, 'country', d.country, "
                        "  'subtype1', d.subtype1, 'subid1', d.subid1, "
                        "  'subtype2', d.subtype2, 'subid2', d.subid2, "
                        "  'redirect_id', d.redirect_id"
                        ") "
                        "FROM {}.opencivicdata_division d "
                        "WHERE d.id IN ("
                        "  SELECT p.division_id FROM {}.opencivicdata_post p "
                        "  JOIN core.organization_identifier oi "
                        "    ON oi.namespace = 'ocd' AND oi.external_id = p.organization_id "
                        "  WHERE p.division_id IS NOT NULL"
                        "  UNION "
                        "  SELECT j.division_id FROM {}.opencivicdata_jurisdiction j "
                        "  JOIN core.jurisdiction cj ON cj.jurisdiction_id = j.id "
                        "  WHERE j.division_id IS NOT NULL"
                        ") "
                        "ON CONFLICT (ocd_division_id) WHERE ocd_division_id IS NOT NULL DO NOTHING"
                    ).format(s, s, s),
                    (artifact_id, SOURCE_ID),
                )
                divisions_inserted = cur.rowcount

                # 2. Posts for all promoted organizations
                cur.execute(
                    sql.SQL(
                        "INSERT INTO core.post "
                        "(organization_id, division_id, ocd_id, label, role, source_artifact_id, metadata) "
                        "SELECT oi.organization_id, cd.division_id, p.id, "
                        "COALESCE(NULLIF(p.label, ''), p.id), NULLIF(p.role, ''), %s::uuid, "
                        "jsonb_build_object("
                        "  'source', %s::text, 'maximum_memberships', p.maximum_memberships, "
                        "  'extras', COALESCE(p.extras, '{{}}'::jsonb)"
                        ") "
                        "FROM {}.opencivicdata_post p "
                        "JOIN core.organization_identifier oi "
                        "  ON oi.namespace = 'ocd' AND oi.external_id = p.organization_id "
                        "LEFT JOIN core.division cd ON cd.ocd_division_id = p.division_id "
                        "ON CONFLICT (ocd_id) WHERE ocd_id IS NOT NULL DO NOTHING"
                    ).format(s),
                    (artifact_id, SOURCE_ID),
                )
                posts_inserted = cur.rowcount

                # 3. Bill documents in per-jurisdiction chunks for promoted bills
                jurs = [
                    str(r["jurisdiction"])
                    for r in cur.execute(
                        "SELECT DISTINCT jurisdiction FROM core.bill "
                        "WHERE ocd_id IS NOT NULL AND jurisdiction <> 'us' "
                        "ORDER BY jurisdiction"
                    ).fetchall()
                ]
                docs_inserted = 0
                bdocs_inserted = 0
                for jur_code in jurs:
                    bill_rows = cur.execute(
                        "SELECT bill_id, ocd_id FROM core.bill "
                        "WHERE jurisdiction = %s AND ocd_id IS NOT NULL",
                        (jur_code,),
                    ).fetchall()
                    bmap = {str(r["ocd_id"]): str(r["bill_id"]) for r in bill_rows}
                    if not bmap:
                        continue
                    bd_rows = _fetch_by_ids(
                        cur,
                        sql.SQL(
                            "SELECT id, bill_id, note, date, classification, extras "
                            "FROM {}.opencivicdata_billdocument "
                            "WHERE bill_id = ANY(%s::text[])"
                        ).format(s),
                        list(bmap.keys()),
                    )
                    if not bd_rows:
                        continue
                    cur.execute(
                        "CREATE TEMP TABLE _os_doc_aux ("
                        "document_type text, source_key text, title text, published_at timestamptz, "
                        "artifact_id uuid, source_member text, metadata jsonb) ON COMMIT DROP"
                    )
                    cur.execute(
                        "CREATE TEMP TABLE _os_bdoc_aux ("
                        "bill_id uuid, source_key text, relation text) ON COMMIT DROP"
                    )
                    with cur.copy(
                        "COPY _os_doc_aux (document_type, source_key, title, published_at, "
                        "artifact_id, source_member, metadata) FROM STDIN"
                    ) as copy_doc:
                        for bd in bd_rows:
                            if bd["bill_id"] not in bmap:
                                continue
                            skey = str(bd["id"])
                            copy_doc.write_row(
                                (
                                    "openstates_bill_document",
                                    skey,
                                    bd["note"] or skey,
                                    _parse_optional_date(bd["date"]),
                                    artifact_id,
                                    "opencivicdata_billdocument",
                                    json.dumps(
                                        {
                                            "source": SOURCE_ID,
                                            "openstates_id": skey,
                                            "classification": bd["classification"],
                                            "date_raw": bd["date"],
                                            "extras": bd["extras"] or {},
                                        }
                                    ),
                                )
                            )
                    with cur.copy(
                        "COPY _os_bdoc_aux (bill_id, source_key, relation) FROM STDIN"
                    ) as copy_bd:
                        for bd in bd_rows:
                            cbid = bmap.get(bd["bill_id"])
                            if cbid is None:
                                continue
                            rel = (bd["classification"] or "").strip() or "document"
                            copy_bd.write_row((cbid, str(bd["id"]), rel))
                    cur.execute(
                        "INSERT INTO core.document "
                        "(document_type, source_key, title, published_at, artifact_id, "
                        "source_member, metadata) "
                        "SELECT document_type, source_key, title, published_at, artifact_id, "
                        "source_member, metadata FROM _os_doc_aux "
                        "ON CONFLICT (document_type, source_key) DO NOTHING"
                    )
                    docs_inserted += cur.rowcount
                    cur.execute(
                        "INSERT INTO core.bill_document (bill_id, document_id, relation) "
                        "SELECT t.bill_id, d.document_id, t.relation "
                        "FROM _os_bdoc_aux t "
                        "JOIN core.document d "
                        "  ON d.document_type = 'openstates_bill_document' "
                        " AND d.source_key = t.source_key "
                        "ON CONFLICT (bill_id, document_id, relation) DO NOTHING"
                    )
                    bdocs_inserted += cur.rowcount
                    active_conn.commit()
            run.record_count = divisions_inserted + posts_inserted + bdocs_inserted
            run.record_target("core.division", "all-states", inserted=divisions_inserted)
            run.record_target("core.post", "all-states", inserted=posts_inserted)
            run.record_target("core.bill_document", "all-states", inserted=bdocs_inserted)
            return {
                "snapshot_key": snapshot_key,
                "jurisdictions_scanned": len(jurs),
                "divisions_inserted": divisions_inserted,
                "posts_inserted": posts_inserted,
                "documents_inserted": docs_inserted,
                "bill_documents_inserted": bdocs_inserted,
            }
    finally:
        if owns_conn:
            active_conn.close()
