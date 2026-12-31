"""Shared read-only SQL query layer for the Investigative Explorer and Warehouse MCP server.

All functions execute parameterized, read-only queries against allowlisted
``core.*``, ``fact.*``, and ``mart.*`` relations. Entities are always returned
with their canonical official identifiers (BioGuide, EIN, UEI, Senate LDA,
OCD, or federal bill key), and dossier lookups resolve strictly by identifier
— never by display-name matching.
"""

from __future__ import annotations

import datetime as dt
import decimal
import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Protocol

import psycopg
from psycopg.rows import dict_row

from ..config import settings
from ..member_report import CARD_LABELS, NOT_COMPARED, card_notes
from . import cold_fec

ENTITY_TYPES = frozenset({"all", "person", "organization", "bill", "clause"})

COVERAGE_NOTES: tuple[str, ...] = (
    "federal court case index (govinfo.uscourts) covers appeals, district, bankruptcy, and special courts (opinion text and Supreme Court not loaded)",
    "hearings (govinfo.hearings) witnesses are unresolved source strings",
)

TIMELINE_KINDS: tuple[str, ...] = ("action", "vote", "amendment_submitted", "amendment_action", "text", "summary", "cost_estimate")

TIMELINE_NOTES: tuple[str, ...] = (
    "Steps of different kinds on the same day are grouped by kind; their order within the day is not known.",
    "Dates are as published. A summary is dated by the stage it describes. A text without a published date is listed last.",
)

PERSON_COVERAGE_NOTES: tuple[str, ...] = (
    "House financial disclosures are not attached to people: no BioGuide bridge exists",
    (
        "PAC direct contributions (24K/24Z) and independent expenditures supporting (24E) vs. "
        "opposing (24A) are always reported separately"
    ),
)

_BILL_CITE_RE = re.compile(
    r"^\s*(?:(?P<congress>\d{2,3})\s+)?"
    r"(?P<prefix>h\.?\s*r\.?|s\.?|h\.?\s*j\.?\s*res\.?|s\.?\s*j\.?\s*res\.?|"
    r"h\.?\s*con\.?\s*res\.?|s\.?\s*con\.?\s*res\.?|h\.?\s*res\.?|s\.?\s*res\.?)"
    r"\s*(?P<number>\d+)\s*$",
    re.IGNORECASE,
)

_STATE_BILL_CITE_RE = re.compile(
    r"^\s*(?P<jurisdiction>[a-z]{2})\s+"
    r"(?:(?P<session>\d{4}(?:-\d{4})?)\s+)?"
    r"(?P<prefix>hb|sb|ab|hjres|sjres|hjr|sjr|hcr|scr|hr|sr|lb|ld|hf|sf)\s*"
    r"(?P<number>\d+)\s*$",
    re.IGNORECASE,
)

_BILL_TYPE_CONGRESS_GOV_SLUG: dict[str, str] = {
    "hr": "house-bill",
    "s": "senate-bill",
    "hjres": "house-joint-resolution",
    "sjres": "senate-joint-resolution",
    "hconres": "house-concurrent-resolution",
    "sconres": "senate-concurrent-resolution",
    "hres": "house-resolution",
    "sres": "senate-resolution",
}


class ReadOnlyConnection(Protocol):
    """Minimal psycopg-compatible connection protocol for query helpers."""

    def execute(self, sql: str, params: tuple[Any, ...] | dict[str, Any] = ...) -> Any: ...


@contextmanager
def connect_readonly(database_url: str | None = None) -> Iterator[psycopg.Connection]:
    """Open a read-only PostgreSQL connection enforced at the session level."""
    conn = psycopg.connect(
        database_url or settings.database_url,
        row_factory=dict_row,
        # jit off: compiling took longer than running in the short questions of the explorer (a series search 1.0 s, without it 0.35 s; 2026-12-26)
        options="-c default_transaction_read_only=on -c statement_timeout=15000 -c jit=off",
    )
    try:
        yield conn
    finally:
        conn.close()


def serialize_value(value: Any) -> Any:
    """Convert PostgreSQL Python types (UUID, Decimal, date/datetime) into JSON-safe values."""
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (dt.datetime, dt.date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: serialize_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize_value(v) for v in value]
    return value


def serialize_rows(rows: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Serialize a list of dict rows into JSON-safe dicts."""
    if not rows:
        return []
    return [{k: serialize_value(v) for k, v in row.items()} for row in rows]


def congress_gov_bill_url(
    legislative_session: str | int | None,
    bill_type: str | None,
    bill_number: str | int | None,
) -> str | None:
    """Build the canonical Congress.gov primary-source URL for a federal bill."""
    if not legislative_session or not bill_type or not bill_number:
        return None
    normalized_type = re.sub(r"[^a-z]", "", str(bill_type).lower())
    slug = _BILL_TYPE_CONGRESS_GOV_SLUG.get(normalized_type)
    if not slug:
        return None
    session_str = str(legislative_session).strip()
    if not session_str.isdigit():
        return None
    return f"https://www.congress.gov/bill/{session_str}th-congress/{slug}/{bill_number}"


def parse_bill_query(query: str) -> tuple[int | None, str, str] | None:
    """Parse shorthand federal bill citations such as ``H.R. 1``, ``hr 1``, or ``119 S 25``."""
    match = _BILL_CITE_RE.match(query or "")
    if not match:
        return None
    congress_raw = match.group("congress")
    congress = int(congress_raw) if congress_raw else None
    bill_type = re.sub(r"[^a-z]", "", match.group("prefix").lower())
    bill_number = match.group("number").lstrip("0") or "0"
    return congress, bill_type, bill_number


def parse_state_bill_query(query: str) -> tuple[str, str | None, str, str] | None:
    """Parse shorthand state bill citations such as ``SD HB 1174`` or ``CA 2024 AB 10``."""
    match = _STATE_BILL_CITE_RE.match(query or "")
    if not match:
        return None
    jurisdiction = match.group("jurisdiction").lower()
    if jurisdiction == "us":
        return None
    session = match.group("session")
    bill_type = match.group("prefix").lower()
    bill_number = match.group("number").lstrip("0") or "0"
    return jurisdiction, session, bill_type, bill_number


def _clamp_limit(limit: int, default: int = 25, maximum: int = 200) -> int:
    if limit < 1:
        return default
    return min(limit, maximum)


def _safe_fetchone(conn: ReadOnlyConnection, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    row = conn.execute(sql, params).fetchone()
    if row is None:
        return None
    return {k: serialize_value(v) for k, v in dict(row).items()}


def _safe_fetchall(conn: ReadOnlyConnection, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    rows = conn.execute(sql, params).fetchall()
    return serialize_rows([dict(r) for r in rows])


def _fetch_section(conn: ReadOnlyConnection, notes: list[str], name: str, sql: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
    """Return one section of a page; if it runs out of time or its table is not built, say so in ``notes`` instead of failing the whole page."""
    try:
        return _safe_fetchall(conn, sql, params)
    except psycopg.errors.QueryCanceled:
        if isinstance(conn, psycopg.Connection):
            conn.rollback()
        notes.insert(0, f"{name} are missing here: the database was too busy to find them in time. Reload the page to try again.")
        return []
    except (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedColumn):
        if isinstance(conn, psycopg.Connection):
            conn.rollback()
        notes.insert(0, f"{name} are missing here: their report table is absent or older than this version of the explorer. Run `research-db build-marts`, then reload the page.")
        return []


def get_warehouse_stats(conn: ReadOnlyConnection) -> dict[str, Any]:
    """Return live warehouse coverage counts for the Investigative Explorer header."""
    stats_row = _safe_fetchone(
        conn,
        """
        SELECT
            (SELECT COALESCE(NULLIF(reltuples, -1)::bigint, 0)
               FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
              WHERE n.nspname = 'core' AND c.relname = 'person') AS people_count,
            (SELECT count(*) FROM mart.mart_member_overview) AS federal_members_count,
            (SELECT COALESCE(NULLIF(reltuples, -1)::bigint, 0)
               FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
              WHERE n.nspname = 'mart' AND c.relname = 'mart_organization_overview') AS organizations_count,
            (SELECT COALESCE(NULLIF(reltuples, -1)::bigint, 0)
               FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
              WHERE n.nspname = 'core' AND c.relname = 'bill') AS bills_count,
            (SELECT COALESCE(NULLIF(reltuples, -1)::bigint, 0)
               FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
              WHERE n.nspname = 'fact' AND c.relname = 'member_vote') AS member_votes_estimate,
            (SELECT count(*) FROM mart.mart_member_campaign_finance) AS campaign_finance_rows,
            (SELECT COALESCE(sum(total_receipts), 0) FROM mart.mart_member_campaign_finance) AS campaign_finance_total_receipts,
            (SELECT COALESCE(NULLIF(reltuples, -1)::bigint, 0)
               FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
              WHERE n.nspname = 'mart' AND c.relname = 'mart_member_pac_transfers') AS pac_transfer_rows,
            (SELECT COALESCE(NULLIF(reltuples, -1)::bigint, 0)
               FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
              WHERE n.nspname = 'mart' AND c.relname = 'mart_nonprofit_organizations') AS nonprofit_organizations_count,
            (SELECT COALESCE(
                (SELECT round((t.freq * c.reltuples)::numeric)::bigint
                   FROM pg_stats s
                   JOIN pg_class c ON c.relname = s.tablename
                   JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = s.schemaname,
                        LATERAL unnest(s.most_common_vals::text::text[], s.most_common_freqs) AS t(elem, freq)
                  WHERE s.schemaname = 'core' AND s.tablename = 'document'
                    AND s.attname = 'document_type' AND t.elem = 'senate_lda_filing'
                  LIMIT 1),
                (SELECT COALESCE(NULLIF(reltuples, -1)::bigint, 0)
                   FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                  WHERE n.nspname = 'mart' AND c.relname = 'mart_lobbying_bill_links'),
                0
            )) AS lobbying_filings_count,
            (SELECT COALESCE(sum(GREATEST(c.reltuples, 0)), 0)::bigint
               FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid
              WHERE i.inhparent = to_regclass('fact.federal_award_year')) AS federal_awards_count,
            (SELECT COALESCE(NULLIF(reltuples, -1)::bigint, 0)
               FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
              WHERE n.nspname = 'core' AND c.relname = 'document_chunk') AS bill_clauses_estimate
        """,
    )
    return {
        "counts": stats_row or {},
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "coverage_notes": list(COVERAGE_NOTES),
    }


def search_bill_clauses(
    conn: ReadOnlyConnection,
    q: str,
    *,
    congress: int | None = None,
    limit: int = 25,
    candidate_cap: int | None = None,
) -> dict[str, Any]:
    """Full-text search over GovInfo bill clauses with highlighted excerpts and source URLs."""
    cleaned = (q or "").strip()
    if not cleaned:
        raise ValueError("Search query 'q' must not be empty.")
    clamped = _clamp_limit(limit, default=25, maximum=100)
    effective_cap = candidate_cap if candidate_cap is not None else min(max(clamped * 8, 80), 250)

    params: list[Any] = [cleaned]
    congress_filter = ""
    if congress is not None:
        congress_filter = "AND d.congress = %s"
        params.append(congress)
    params.extend([effective_cap, clamped])

    rows = _safe_fetchall(
        conn,
        f"""
        WITH query AS (
            SELECT websearch_to_tsquery('english', %s) AS tsq
        ),
        candidates AS (
            SELECT
                c.chunk_id,
                c.document_id,
                c.ordinal,
                c.text,
                c.metadata,
                d.congress,
                d.bill_type,
                d.bill_number,
                d.version_code,
                d.canonical_url,
                d.artifact_id AS source_artifact_id
            FROM core.document_chunk c
            JOIN core.document d ON d.document_id = c.document_id
            CROSS JOIN query
            WHERE d.document_type = 'govinfo_bill_text'
              AND to_tsvector('english', c.text) @@ query.tsq
              {congress_filter}
            LIMIT %s
        )
        SELECT
            cand.chunk_id,
            cand.document_id,
            cand.ordinal,
            cand.congress,
            cand.bill_type,
            cand.bill_number,
            cand.version_code,
            cand.metadata ->> 'section_number' AS section_number,
            cand.metadata ->> 'heading' AS heading,
            cand.metadata -> 'structural_path' AS structural_path,
            ts_headline(
                'english',
                left(cand.text, 4000),
                query.tsq,
                'StartSel=<mark>, StopSel=</mark>, MaxWords=45, MinWords=18, ShortWord=3'
            ) AS excerpt,
            ts_rank_cd(to_tsvector('english', left(cand.text, 4000)), query.tsq) AS rank,
            cand.canonical_url,
            cand.source_artifact_id,
            'established'::text AS reliability_tier
        FROM candidates cand
        CROSS JOIN query
        ORDER BY rank DESC, cand.congress DESC NULLS LAST, cand.ordinal ASC
        LIMIT %s
        """,
        tuple(params),
    )
    for row in rows:
        if not row.get("canonical_url"):
            row["canonical_url"] = congress_gov_bill_url(
                row.get("congress"), row.get("bill_type"), row.get("bill_number")
            )
    return {
        "query": cleaned,
        "congress": congress,
        "count": len(rows),
        "results": rows,
    }


GAP_CHECKS = {"bills-numbered-without-gap": "federal bills", "amendments-listed-are-held": "amendments"}
_GAP = re.compile(r"(\d+) (\w+): (\d+) ")


def get_known_gaps(conn: ReadOnlyConnection) -> list[str]:
    """What the last data checks found missing among bills and amendments, in plain words; empty once it is loaded."""
    rows = _safe_fetchall(
        conn,
        """
        SELECT DISTINCT ON (check_id) check_id, status, problem_count, problems, checked_at::date AS checked_on
        FROM ingest.data_check WHERE check_id = ANY(%s) ORDER BY check_id, checked_at DESC
        """,
        (list(GAP_CHECKS),),
    )
    gaps = []
    for row in rows:
        found = [m.groups() for m in map(_GAP.match, row["problems"] or []) if m] if row["status"] == "fail" else []
        if found:
            total = sum(int(n) for _, _, n in found)
            where = ", ".join(f"{congress} {kind.upper()} ({int(n):,})" for congress, kind, n in sorted(found, key=lambda f: (int(f[0]), f[1])))
            more = "At least " if row["problem_count"] > len(found) else ""  # only the first problems of a check are stored
            gaps.append(f"{more}{total:,} {GAP_CHECKS[row['check_id']]} are known to be missing, by Congress and kind: {where}. Checked {row['checked_on']}.")
    return gaps


def why_bill_is_absent(conn: ReadOnlyConnection, congress: int, bill_type: str) -> str:
    """A sentence for the page of a bill we do not hold, when the last check found bills of its kind missing; else empty."""
    row = _safe_fetchone(
        conn,
        "SELECT status, problem_count, problems, checked_at::date AS checked_on FROM ingest.data_check WHERE check_id = %s ORDER BY checked_at DESC LIMIT 1",
        ("bills-numbered-without-gap",),
    )
    kind = re.sub(r"[^a-z]", "", bill_type.lower())
    for problem in (row["problems"] or []) if row and row["status"] == "fail" else []:
        if (gap := _GAP.match(problem)) and gap.group(1, 2) == (str(congress), kind):
            return f" It may be one we do not have yet: of this Congress and kind, {int(gap[3]):,} are known to be missing here (checked {row['checked_on']}). Congress.gov may have it."
    if row and row["status"] == "fail" and row["problem_count"] > len(row["problems"] or []):  # only the first problems of a check are stored
        return f" Bills of several Congresses are known to be missing here (checked {row['checked_on']}); the stored list is cut short, so this one may be among them."
    return ""


def search_entities(
    conn: ReadOnlyConnection,
    q: str,
    *,
    entity_type: str = "all",
    limit: int = 25,
) -> dict[str, Any]:
    """Unified search over canonical people, organizations, bills, and bill clauses.

    Returns official identifiers so callers can open identifier-keyed dossiers
    without ever performing display-name joins.
    """
    cleaned = (q or "").strip()
    if not cleaned:
        raise ValueError("Search query 'q' must not be empty.")
    if entity_type not in ENTITY_TYPES:
        raise ValueError(f"entity_type must be one of {sorted(ENTITY_TYPES)}")

    clamped = _clamp_limit(limit, default=25, maximum=100)
    per_kind = clamped if entity_type != "all" else min(clamped, 10)
    like_pattern = f"%{cleaned}%"

    people: list[dict[str, Any]] = []
    organizations: list[dict[str, Any]] = []
    bills: list[dict[str, Any]] = []
    clauses: list[dict[str, Any]] = []

    if entity_type in {"all", "person"}:
        people = _safe_fetchall(
            conn,
            """
            WITH candidate_ids AS (
                (SELECT person_id FROM core.person WHERE full_name ILIKE %s LIMIT 150)
                UNION
                (SELECT person_id FROM core.person_identifier WHERE external_id = %s LIMIT 25)
            )
            SELECT
                p.person_id,
                p.full_name,
                COALESCE(bg.namespace, os_id.namespace, any_id.namespace) AS primary_namespace,
                COALESCE(bg.external_id, os_id.external_id, any_id.external_id) AS primary_external_id,
                mo.career_recorded_votes,
                mo.career_bills_sponsored,
                mo.fec_total_receipts,
                mo.fec_cycles_reported,
                st.state_jurisdiction,
                st.state_recorded_votes,
                COALESCE(mo.reliability_tier, 'established') AS reliability_tier
            FROM candidate_ids cid
            JOIN core.person p ON p.person_id = cid.person_id
            LEFT JOIN LATERAL (
                SELECT namespace, external_id
                FROM core.person_identifier
                WHERE person_id = p.person_id AND namespace = 'bioguide'
                ORDER BY external_id
                LIMIT 1
            ) bg ON TRUE
            LEFT JOIN LATERAL (
                SELECT namespace, external_id
                FROM core.person_identifier
                WHERE person_id = p.person_id AND namespace = 'openstates'
                ORDER BY external_id
                LIMIT 1
            ) os_id ON TRUE
            LEFT JOIN LATERAL (
                SELECT namespace, external_id
                FROM core.person_identifier
                WHERE person_id = p.person_id
                ORDER BY namespace, external_id
                LIMIT 1
            ) any_id ON TRUE
            LEFT JOIN mart.mart_member_overview mo ON mo.person_id = p.person_id
            LEFT JOIN LATERAL (
                SELECT
                    min(jurisdiction) AS state_jurisdiction,
                    sum(total_recorded_votes)::bigint AS state_recorded_votes
                FROM mart.mart_state_member_voting_profile
                WHERE person_id = p.person_id
            ) st ON TRUE
            WHERE COALESCE(bg.external_id, os_id.external_id, any_id.external_id) IS NOT NULL
            ORDER BY
                (COALESCE(bg.external_id, os_id.external_id) = %s) DESC NULLS LAST,
                (mo.person_id IS NOT NULL) DESC,
                (st.state_recorded_votes IS NOT NULL) DESC,
                similarity(p.full_name, %s) DESC,
                p.full_name ASC
            LIMIT %s
            """,
            (like_pattern, cleaned, cleaned, cleaned, per_kind),
        )

    if entity_type in {"all", "organization"}:
        organizations = _safe_fetchall(
            conn,
            """
            WITH candidate_ids AS (
                (SELECT organization_id FROM core.organization WHERE name ILIKE %s LIMIT 150)
                UNION
                (SELECT organization_id FROM core.organization_identifier WHERE external_id = %s LIMIT 25)
            )
            SELECT
                o.organization_id,
                o.name AS organization_name,
                o.organization_type,
                COALESCE(pref.namespace, any_id.namespace) AS primary_namespace,
                COALESCE(pref.external_id, any_id.external_id) AS primary_external_id,
                'established'::text AS reliability_tier
            FROM candidate_ids cid
            JOIN core.organization o ON o.organization_id = cid.organization_id
            LEFT JOIN LATERAL (
                SELECT namespace, external_id
                FROM core.organization_identifier
                WHERE organization_id = o.organization_id
                  AND namespace IN ('ein', 'uei', 'senate_lda_registrant', 'senate_lda_client', 'ocd')
                ORDER BY CASE namespace
                    WHEN 'ein' THEN 1
                    WHEN 'uei' THEN 2
                    WHEN 'senate_lda_registrant' THEN 3
                    WHEN 'senate_lda_client' THEN 4
                    ELSE 5
                END, external_id
                LIMIT 1
            ) pref ON TRUE
            LEFT JOIN LATERAL (
                SELECT namespace, external_id
                FROM core.organization_identifier
                WHERE organization_id = o.organization_id
                ORDER BY namespace, external_id
                LIMIT 1
            ) any_id ON TRUE
            WHERE COALESCE(pref.external_id, any_id.external_id) IS NOT NULL
            ORDER BY
                (COALESCE(pref.external_id, any_id.external_id) = %s) DESC NULLS LAST,
                similarity(o.name, %s) DESC,
                o.name ASC
            LIMIT %s
            """,
            (like_pattern, cleaned, cleaned, cleaned, per_kind),
        )

    if entity_type in {"all", "bill"}:
        parsed_bill = parse_bill_query(cleaned)
        parsed_state_bill = None if parsed_bill is not None else parse_state_bill_query(cleaned)
        if parsed_bill is not None:
            b_congress, b_type, b_number = parsed_bill
            bill_params: list[Any] = [b_type, b_number]
            congress_sql = ""
            if b_congress is not None:
                congress_sql = "AND b.legislative_session = %s"
                bill_params.append(str(b_congress))
            bill_params.append(per_kind)
            bills = _safe_fetchall(
                conn,
                f"""
                SELECT
                    b.bill_id,
                    b.jurisdiction,
                    b.legislative_session,
                    b.bill_type,
                    b.bill_number,
                    b.title,
                    b.introduced_date,
                    b.latest_action_date,
                    b.latest_action,
                    'established'::text AS reliability_tier
                FROM core.bill b
                WHERE b.jurisdiction = 'us'
                  AND lower(b.bill_type) = %s
                  AND b.bill_number = %s
                  {congress_sql}
                ORDER BY b.legislative_session DESC, b.latest_action_date DESC NULLS LAST
                LIMIT %s
                """,
                tuple(bill_params),
            )
        elif parsed_state_bill is not None:
            s_jur, s_session, s_type, s_number = parsed_state_bill
            st_params: list[Any] = [s_jur, s_type, s_number]
            session_sql = ""
            if s_session is not None:
                session_sql = "AND b.legislative_session = %s"
                st_params.append(s_session)
            st_params.append(per_kind)
            bills = _safe_fetchall(
                conn,
                f"""
                SELECT
                    b.bill_id,
                    b.jurisdiction,
                    b.legislative_session,
                    b.bill_type,
                    b.bill_number,
                    b.title,
                    b.introduced_date,
                    b.latest_action_date,
                    b.latest_action,
                    'established'::text AS reliability_tier
                FROM core.bill b
                WHERE lower(b.jurisdiction) = %s
                  AND lower(b.bill_type) = %s
                  AND b.bill_number = %s
                  {session_sql}
                ORDER BY b.legislative_session DESC, b.latest_action_date DESC NULLS LAST
                LIMIT %s
                """,
                tuple(st_params),
            )
        else:
            bills = _safe_fetchall(
                conn,
                """
                SELECT
                    b.bill_id,
                    b.jurisdiction,
                    b.legislative_session,
                    b.bill_type,
                    b.bill_number,
                    b.title,
                    b.introduced_date,
                    b.latest_action_date,
                    b.latest_action,
                    'established'::text AS reliability_tier
                FROM core.bill b
                WHERE b.title IS NOT NULL
                  AND to_tsvector('english', b.title) @@ websearch_to_tsquery('english', %s)
                ORDER BY
                    (b.jurisdiction = 'us') DESC,
                    b.latest_action_date DESC NULLS LAST,
                    ts_rank_cd(to_tsvector('english', b.title), websearch_to_tsquery('english', %s)) DESC
                LIMIT %s
                """,
                (cleaned, cleaned, per_kind),
            )
        for row in bills:
            if row.get("jurisdiction") == "us":
                row["canonical_url"] = congress_gov_bill_url(
                    row.get("legislative_session"),
                    row.get("bill_type"),
                    row.get("bill_number"),
                )

    if entity_type in {"all", "clause"}:
        clause_limit = min(per_kind, 10)
        cap = min(clause_limit * 4, 40) if entity_type == "all" else None
        clause_resp = search_bill_clauses(conn, cleaned, limit=clause_limit, candidate_cap=cap)
        clauses = clause_resp["results"]

    return {
        "query": cleaned,
        "type": entity_type,
        "people": people,
        "organizations": organizations,
        "bills": bills,
        "clauses": clauses,
        "known_gaps": get_known_gaps(conn) if entity_type in {"all", "bill"} else [],
        "total_results": len(people) + len(organizations) + len(bills) + len(clauses),
    }


def get_person_dossier(
    conn: ReadOnlyConnection,
    namespace: str,
    external_id: str,
    *,
    limit: int = 100,
) -> dict[str, Any]:
    """Return a complete, identifier-keyed politician dossier with separated PAC spending."""
    ns = (namespace or "").strip().lower()
    ext_id = (external_id or "").strip()
    if not ns or not ext_id:
        raise ValueError("namespace and external_id are required.")
    clamped = _clamp_limit(limit, default=100, maximum=250)
    notes = [*COVERAGE_NOTES, *PERSON_COVERAGE_NOTES]

    resolved = _safe_fetchone(
        conn,
        "SELECT person_id FROM core.person_identifier WHERE namespace = %s AND external_id = %s",
        (ns, ext_id),
    )
    if resolved is None:
        return {
            "status": "unresolved",
            "requested": {"namespace": ns, "external_id": ext_id},
            "person": None,
            "identifiers": [],
            "overview": None,
            "voting_profiles": [],
            "state_voting_profiles": [],
            "executive_terms": [],
            "legislative_profiles": [],
            "campaign_finance": [],
            "pac_summary": None,
            "pac_transfers": [],
            "committees": [],
            "sponsored_bills": [],
            "recent_votes": [],
            "timeline": [],
            "coverage_notes": notes,
        }

    person_id = resolved["person_id"]
    person = _safe_fetchone(
        conn,
        """
        SELECT person_id, full_name, given_name, family_name, birthday, gender
        FROM core.person
        WHERE person_id = %s
        """,
        (person_id,),
    )
    identifiers = _safe_fetchall(
        conn,
        """
        SELECT namespace, external_id, valid_from, valid_to
        FROM core.person_identifier
        WHERE person_id = %s
        ORDER BY namespace, external_id
        """,
        (person_id,),
    )
    overview = _safe_fetchone(
        conn,
        "SELECT * FROM mart.mart_member_overview WHERE person_id = %s",
        (person_id,),
    )
    voting_profiles = _safe_fetchall(
        conn,
        """
        SELECT * FROM mart.mart_member_voting_profile
        WHERE person_id = %s
        ORDER BY legislative_session DESC
        """,
        (person_id,),
    )
    state_voting_profiles = _safe_fetchall(
        conn,
        """
        SELECT
            person_id, openstates_person_id, full_name, primary_party,
            jurisdiction, legislative_session, chamber,
            total_recorded_votes, attended_votes, attendance_rate,
            yea_votes, nay_votes, not_voting_votes, other_votes,
            earliest_vote_at, latest_vote_at, metric_version
        FROM mart.mart_state_member_voting_profile
        WHERE person_id = %s
        ORDER BY legislative_session DESC, jurisdiction ASC
        """,
        (person_id,),
    )
    executive_terms = _safe_fetchall(
        conn,
        """
        SELECT
            membership_id, person_id, bioguide_id, govtrack_id, full_name,
            role, start_date, end_date, party, how_took_office,
            congress_recorded_votes, congress_bills_sponsored, metric_version
        FROM mart.mart_executive_terms
        WHERE person_id = %s
        ORDER BY start_date DESC NULLS LAST
        """,
        (person_id,),
    )
    legislative_profiles = _safe_fetchall(
        conn,
        """
        SELECT * FROM mart.mart_member_legislative_profile
        WHERE person_id = %s
        ORDER BY legislative_session DESC
        """,
        (person_id,),
    )
    campaign_finance = _safe_fetchall(
        conn,
        """
        SELECT
            cycle, fec_candidate_id, fec_candidate_name, fec_party,
            office_state, office_district, incumbent_challenger_status,
            total_receipts, total_disbursements, cash_on_hand_end,
            individual_contributions, pac_contributions, party_contributions,
            candidate_contributions, candidate_loans, debts_owed_by,
            source_artifact_id, reliability_tier, metric_version
        FROM mart.mart_member_campaign_finance
        WHERE person_id = %s
        ORDER BY cycle DESC
        """,
        (person_id,),
    )
    pac_summary = _safe_fetchone(
        conn,
        """
        SELECT
            count(*) AS pac_committee_cycle_rows,
            count(DISTINCT committee_id) AS distinct_pacs,
            min(cycle) AS earliest_cycle,
            max(cycle) AS latest_cycle,
            COALESCE(sum(contribution_amount), 0) AS direct_contributions,
            COALESCE(sum(coordinated_party_amount), 0) AS coordinated_party_spending,
            COALESCE(sum(independent_support_amount), 0) AS outside_spending_support,
            COALESCE(sum(independent_oppose_amount), 0) AS outside_spending_oppose,
            COALESCE(sum(communication_support_amount), 0) AS communication_support,
            COALESCE(sum(communication_oppose_amount), 0) AS communication_oppose,
            COALESCE(sum(other_amount), 0) AS other_pac_amount,
            'established'::text AS reliability_tier
        FROM mart.mart_member_pac_transfers
        WHERE person_id = %s
        """,
        (person_id,),
    )
    pac_transfers = _safe_fetchall(
        conn,
        """
        SELECT
            cycle, fec_candidate_id, committee_id, committee_name, committee_type,
            connected_org_name, transaction_count, memo_transaction_count,
            contribution_amount, coordinated_party_amount,
            independent_support_amount, independent_oppose_amount,
            communication_support_amount, communication_oppose_amount,
            other_amount, earliest_transaction_date, latest_transaction_date,
            source_artifact_id, reliability_tier, metric_version
        FROM mart.mart_member_pac_transfers
        WHERE person_id = %s
        ORDER BY
            (abs(COALESCE(contribution_amount, 0))
             + abs(COALESCE(independent_support_amount, 0))
             + abs(COALESCE(independent_oppose_amount, 0))) DESC,
            cycle DESC
        LIMIT %s
        """,
        (person_id, clamped),
    )
    committees = _safe_fetchall(
        conn,
        """
        SELECT
            thomas_key, parent_thomas_key, committee_kind, committee_chamber,
            committee_name, committee_party_side, committee_rank, committee_title,
            coverage_scope
        FROM mart.mart_member_current_committees
        WHERE person_id = %s
        ORDER BY committee_kind, committee_name
        """,
        (person_id,),
    )
    sponsored_bills = _fetch_section(
        conn,
        notes,
        "Sponsored bills",
        """
        WITH newest AS MATERIALIZED (
            SELECT b.bill_id
            FROM (SELECT DISTINCT bill_id FROM core.bill_sponsorship WHERE person_id = %s AND role = 'sponsor') own
            JOIN core.bill b ON b.bill_id = own.bill_id
            ORDER BY b.introduced_date DESC NULLS LAST, b.bill_id
            LIMIT %s
        )
        SELECT
            b.bill_id,
            b.jurisdiction,
            b.legislative_session,
            b.bill_type,
            b.bill_number,
            b.title,
            b.introduced_date,
            b.latest_action_date,
            b.latest_action,
            'sponsor'::text AS role,
            'established'::text AS reliability_tier
        FROM newest
        JOIN core.bill b USING (bill_id)
        ORDER BY b.introduced_date DESC NULLS LAST, b.bill_id
        """,
        (person_id, min(clamped, 50)),
    )
    for bill in sponsored_bills:
        if bill.get("jurisdiction") == "us":
            bill["canonical_url"] = congress_gov_bill_url(
                bill.get("legislative_session"), bill.get("bill_type"), bill.get("bill_number")
            )

    # A member of Congress has up to 20,000 votes; the newest 50 are in the last Congresses served (one more, in case the summary is older than the votes).
    last = str(voting_profiles[0].get("legislative_session") or "") if voting_profiles else ""
    sessions = [str(int(last) + step) for step in (-1, 0, 1)] if last.isdigit() else None
    recent_votes = _fetch_section(
        conn,
        notes,
        "Recent votes",
        """
        WITH newest AS MATERIALIZED (
            SELECT mv.roll_call_id, mv.position
            FROM fact.member_vote mv
            JOIN core.roll_call rc ON rc.roll_call_id = mv.roll_call_id
            WHERE mv.person_id = %s AND (%s::text[] IS NULL OR (rc.jurisdiction = 'us' AND rc.legislative_session = ANY(%s::text[])))
            ORDER BY rc.occurred_at DESC NULLS LAST, mv.roll_call_id
            LIMIT %s
        )
        SELECT
            mv.roll_call_id,
            rc.jurisdiction,
            rc.legislative_session,
            rc.chamber,
            rc.external_id AS roll_call_external_id,
            rc.occurred_at,
            rc.question,
            rc.result AS roll_call_result,
            mv.position,
            rc.bill_id,
            b.bill_type,
            b.bill_number,
            b.title AS bill_title
        FROM newest mv
        JOIN core.roll_call rc ON rc.roll_call_id = mv.roll_call_id
        LEFT JOIN core.bill b ON b.bill_id = rc.bill_id
        ORDER BY rc.occurred_at DESC NULLS LAST, mv.roll_call_id
        """,
        (person_id, sessions, sessions, min(clamped, 50)),
    )
    for vote in recent_votes:
        if vote.get("jurisdiction") == "us" and vote.get("bill_type") and vote.get("bill_number"):
            vote["canonical_url"] = congress_gov_bill_url(
                vote.get("legislative_session"), vote.get("bill_type"), vote.get("bill_number")
            )

    # Build a unified dated timeline from verified primary-source records.
    timeline: list[dict[str, Any]] = []
    for bill in sponsored_bills[:20]:
        timeline.append(
            {
                "domain": "legislation",
                "occurred_at": bill.get("introduced_date") or bill.get("latest_action_date"),
                "title": f"Sponsored {str(bill.get('bill_type', '')).upper()} {bill.get('bill_number')} ({bill.get('legislative_session')}): {bill.get('title') or 'Untitled'}",
                "role": "sponsor",
                "amount": None,
                "canonical_url": bill.get("canonical_url"),
                "reliability_tier": "established",
            }
        )
    for cf in campaign_finance[:12]:
        fec_id = cf.get("fec_candidate_id")
        fec_url = f"https://www.fec.gov/data/candidate/{fec_id}/?cycle={cf.get('cycle')}" if fec_id else None
        timeline.append(
            {
                "domain": "campaign_finance",
                "occurred_at": f"{cf.get('cycle')}-12-31" if cf.get("cycle") else None,
                "title": f"FEC Cycle {cf.get('cycle')} Candidate Summary ({cf.get('fec_party') or ''} {cf.get('office_state') or ''})".strip(),
                "role": "candidate_receipts",
                "amount": cf.get("total_receipts"),
                "canonical_url": fec_url,
                "reliability_tier": cf.get("reliability_tier") or "established",
            }
        )
    for vote in recent_votes[:20]:
        timeline.append(
            {
                "domain": "vote",
                "occurred_at": vote.get("occurred_at"),
                "title": f"Voted {vote.get('position')} ({vote.get('chamber')}): {vote.get('question') or vote.get('bill_title') or vote.get('roll_call_external_id')}",
                "role": vote.get("position"),
                "amount": None,
                "canonical_url": vote.get("canonical_url"),
                "reliability_tier": "established",
            }
        )
    timeline.sort(key=lambda item: str(item.get("occurred_at") or ""), reverse=True)

    return {
        "status": "resolved",
        "requested": {"namespace": ns, "external_id": ext_id},
        "person": person,
        "identifiers": identifiers,
        "overview": overview,
        "voting_profiles": voting_profiles,
        "state_voting_profiles": state_voting_profiles,
        "executive_terms": executive_terms,
        "legislative_profiles": legislative_profiles,
        "campaign_finance": campaign_finance,
        "pac_summary": pac_summary,
        "pac_transfers": pac_transfers,
        "committees": committees,
        "sponsored_bills": sponsored_bills,
        "recent_votes": recent_votes,
        "timeline": timeline[:clamped],
        "coverage_notes": notes,
    }


def get_organization_dossier(
    conn: ReadOnlyConnection,
    namespace: str,
    external_id: str,
    *,
    limit: int = 100,
) -> dict[str, Any]:
    """Return a complete, identifier-keyed organization dossier (IRS 990, LDA, USAspending)."""
    ns = (namespace or "").strip().lower()
    ext_id = (external_id or "").strip()
    if not ns or not ext_id:
        raise ValueError("namespace and external_id are required.")
    clamped = _clamp_limit(limit, default=100, maximum=250)
    notes = list(COVERAGE_NOTES)

    resolved = _safe_fetchone(
        conn,
        "SELECT organization_id FROM core.organization_identifier WHERE namespace = %s AND external_id = %s",
        (ns, ext_id),
    )
    if resolved is None:
        return {
            "status": "unresolved",
            "requested": {"namespace": ns, "external_id": ext_id},
            "organization": None,
            "identifiers": [],
            "overview": None,
            "nonprofit_summary": None,
            "lobbying_filings": [],
            "lobbying_bill_links": [],
            "federal_awards": [],
            "timeline": [],
            "coverage_notes": notes,
        }

    org_id = resolved["organization_id"]
    organization = _safe_fetchone(
        conn,
        """
        SELECT organization_id, name, organization_type, jurisdiction_geoid
        FROM core.organization
        WHERE organization_id = %s
        """,
        (org_id,),
    )
    identifiers = _safe_fetchall(
        conn,
        """
        SELECT namespace, external_id
        FROM core.organization_identifier
        WHERE organization_id = %s
        ORDER BY namespace, external_id
        """,
        (org_id,),
    )
    overview = _safe_fetchone(
        conn,
        "SELECT * FROM mart.mart_organization_overview WHERE organization_id = %s",
        (org_id,),
    )
    nonprofit_summary = _safe_fetchone(
        conn,
        "SELECT * FROM mart.mart_nonprofit_organizations WHERE organization_id = %s",
        (org_id,),
    )
    lobbying_filings = _safe_fetchall(
        conn,
        """
        SELECT
            document_id, filing_uuid, filing_year, filing_period, filing_type,
            posted_at, lda_registrant_id, registrant_name, lda_client_id, client_name,
            lobbying_income, lobbying_expenses, canonical_url, source_artifact_id,
            reliability_tier, metric_version
        FROM mart.mart_lobbying_filings
        WHERE registrant_organization_id = %s OR client_organization_id = %s
        ORDER BY posted_at DESC NULLS LAST, filing_year DESC
        LIMIT %s
        """,
        (org_id, org_id, clamped),
    )
    lobbying_bill_links = _safe_fetchall(
        conn,
        """
        SELECT
            filing_uuid, filing_year, inferred_congress, congress_basis,
            issue_code, raw_bill_citation, bill_type, bill_number, bill_id,
            bill_link_status, canonical_url, source_artifact_id, reliability_tier
        FROM mart.mart_lobbying_bill_links
        WHERE registrant_organization_id = %s OR client_organization_id = %s
        ORDER BY filing_year DESC, raw_bill_citation ASC
        LIMIT %s
        """,
        (org_id, org_id, clamped),
    )
    federal_awards = _safe_fetchall(
        conn,
        """
        SELECT
            award_id, award_group, award_amount, recipient_name, recipient_uei,
            awarding_agency, awarding_sub_agency, start_date, end_date,
            description, congressional_district_geoid, place_of_performance_state_code,
            canonical_url, source_artifact_id, reliability_tier
        FROM mart.mart_federal_awards_by_district
        WHERE recipient_organization_id = %s
        ORDER BY award_amount DESC NULLS LAST
        LIMIT %s
        """,
        (org_id, clamped),
    )

    timeline: list[dict[str, Any]] = []
    for filing in lobbying_filings[:30]:
        amount = (
            filing.get("lobbying_income")
            if filing.get("lobbying_income") is not None
            else filing.get("lobbying_expenses")
        )
        timeline.append(
            {
                "domain": "lobbying",
                "occurred_at": filing.get("posted_at") or (f"{filing.get('filing_year')}-01-01" if filing.get("filing_year") else None),
                "title": f"Senate LDA {filing.get('filing_year')} {filing.get('filing_period') or ''}: {filing.get('registrant_name') or ''} / {filing.get('client_name') or ''}".strip(),
                "role": filing.get("filing_type") or "lobbying_filing",
                "amount": amount,
                "canonical_url": filing.get("canonical_url"),
                "reliability_tier": filing.get("reliability_tier") or "established",
            }
        )
    for award in federal_awards[:30]:
        timeline.append(
            {
                "domain": "federal_award",
                "occurred_at": award.get("start_date"),
                "title": f"USAspending {award.get('award_group') or 'Award'} ({award.get('awarding_agency') or 'Federal'}): {award.get('description') or award.get('award_id')}",
                "role": award.get("award_group") or "recipient",
                "amount": award.get("award_amount"),
                "canonical_url": award.get("canonical_url"),
                "reliability_tier": award.get("reliability_tier") or "established",
            }
        )
    timeline.sort(key=lambda item: str(item.get("occurred_at") or ""), reverse=True)

    return {
        "status": "resolved",
        "requested": {"namespace": ns, "external_id": ext_id},
        "organization": organization,
        "identifiers": identifiers,
        "overview": overview,
        "nonprofit_summary": nonprofit_summary,
        "lobbying_filings": lobbying_filings,
        "lobbying_bill_links": lobbying_bill_links,
        "federal_awards": federal_awards,
        "timeline": timeline[:clamped],
        "coverage_notes": notes,
    }


def get_bill_dossier(
    conn: ReadOnlyConnection,
    congress: int,
    bill_type: str,
    bill_number: str,
    *,
    limit: int = 100,
) -> dict[str, Any]:
    """Return a federal bill dossier with sponsors, actions, votes, clauses, and citations."""
    clean_type = re.sub(r"[^a-z]", "", (bill_type or "").lower())
    clean_number = str(bill_number or "").strip()
    if congress < 1 or not clean_type or not clean_number:
        raise ValueError("congress, bill_type, and bill_number are required.")
    clamped = _clamp_limit(limit, default=100, maximum=250)

    bill = _safe_fetchone(
        conn,
        """
        SELECT
            b.bill_id,
            b.jurisdiction,
            b.legislative_session,
            b.bill_type,
            b.bill_number,
            b.title,
            b.introduced_date,
            b.latest_action_date,
            b.latest_action,
            (SELECT bs.text FROM core.bill_summary bs
              WHERE bs.bill_id = b.bill_id
              ORDER BY bs.action_date DESC NULLS LAST LIMIT 1) AS plain_language_summary,
            -- the publisher's files for three bills also name a law of another Congress
            (SELECT count(*) FROM core.bill_law bl WHERE bl.bill_id = b.bill_id AND split_part(bl.law_number, '-', 1) = b.legislative_session) AS enacted_law_count,
            (SELECT string_agg(DISTINCT bl.law_number, ', ' ORDER BY bl.law_number) FROM core.bill_law bl
              WHERE bl.bill_id = b.bill_id AND split_part(bl.law_number, '-', 1) = b.legislative_session) AS enacted_law_number,
            -- a private law may bear the number of a public one
            ARRAY(SELECT DISTINCT bl.law_number FROM core.bill_law bl WHERE bl.bill_id = b.bill_id AND bl.law_type = 'Public Law'
              AND split_part(bl.law_number, '-', 1) = b.legislative_session ORDER BY 1) AS public_law_numbers,
            EXISTS (SELECT 1 FROM core.bill_law bl WHERE bl.bill_id = b.bill_id AND split_part(bl.law_number, '-', 1) = b.legislative_session) AS is_enacted_law,
            (SELECT count(*) FROM core.bill_sponsorship sp
              WHERE sp.bill_id = b.bill_id AND sp.role = 'sponsor') AS sponsor_count,
            (SELECT count(*) FROM core.bill_sponsorship sp
              WHERE sp.bill_id = b.bill_id AND sp.role = 'cosponsor') AS cosponsor_count,
            (SELECT count(*) FROM core.roll_call rc WHERE rc.bill_id = b.bill_id) AS linked_roll_call_count,
            'established'::text AS reliability_tier
        FROM core.bill b
        WHERE b.jurisdiction = 'us'
          AND b.legislative_session = %s
          AND lower(b.bill_type) = %s
          AND b.bill_number = %s
        LIMIT 1
        """,
        (str(congress), clean_type, clean_number),
    )
    if bill is None:
        return {
            "status": "unresolved",
            "requested": {
                "congress": congress,
                "bill_type": clean_type,
                "bill_number": clean_number,
            },
            "bill": None,
            "sponsors": [],
            "actions": [],
            "roll_calls": [],
            "lobbying": None,
            "lobbying_links": [],
            "clauses": [],
            "citations": [],
            "coverage_notes": list(COVERAGE_NOTES),
        }

    bill["canonical_url"] = congress_gov_bill_url(congress, clean_type, clean_number)
    bill_id = bill["bill_id"]

    sponsors = _safe_fetchall(
        conn,
        """
        SELECT DISTINCT ON (bs.member_namespace, bs.member_external_id, bs.role)
            bs.person_id,
            bs.member_namespace,
            bs.member_external_id,
            bs.role,
            p.full_name
        FROM core.bill_sponsorship bs
        LEFT JOIN core.person p ON p.person_id = bs.person_id
        WHERE bs.bill_id = %s
        ORDER BY bs.member_namespace, bs.member_external_id, bs.role
        LIMIT %s
        """,
        (bill_id, clamped),
    )
    sponsors.sort(key=lambda r: (0 if r.get("role") == "sponsor" else 1, r.get("full_name") or ""))

    actions = _safe_fetchall(
        conn,
        """
        SELECT bill_action_id, action_date, description, classification
        FROM core.bill_action
        WHERE bill_id = %s
        ORDER BY action_date DESC NULLS LAST, source_ordinal NULLS LAST
        LIMIT %s
        """,
        (bill_id, min(clamped, 100)),
    )
    roll_calls = _safe_fetchall(
        conn,
        """
        SELECT roll_call_id, chamber, external_id, occurred_at, question, result
        FROM core.roll_call
        WHERE bill_id = %s
        ORDER BY occurred_at DESC NULLS LAST
        LIMIT %s
        """,
        (bill_id, min(clamped, 50)),
    )
    lobbying_trouble: list[str] = []
    lobbying_links = _fetch_section(
        conn,
        lobbying_trouble,
        "Lobbying reports",
        """
        WITH newest AS MATERIALIZED (
            SELECT * FROM mart.mart_lobbying_bill_links WHERE bill_id = %s
            ORDER BY posted_on DESC NULLS LAST, filing_uuid LIMIT %s
        )
        SELECT
            n.filing_uuid, n.filing_year, n.posted_on, n.inferred_congress, n.congress_basis,
            n.issue_code, n.raw_bill_citation, n.bill_link_status, n.canonical_url, n.reliability_tier,
            client.name AS client_name, firm.name AS registrant_name
        FROM newest n
        LEFT JOIN core.organization client ON client.organization_id = n.client_organization_id
        LEFT JOIN core.organization firm ON firm.organization_id = n.registrant_organization_id
        ORDER BY n.posted_on DESC NULLS LAST, n.filing_uuid
        """,
        (bill_id, min(clamped, 50)),
    )
    lobbying = get_bill_lobbying(conn, bill_id) if lobbying_links else None
    clauses = _safe_fetchall(
        conn,
        """
        SELECT
            chunk_id, document_id, ordinal, version_code, bill_stage,
            section_number, heading, structural_path, token_count,
            left(clause_text, 1200) AS clause_excerpt,
            canonical_url, reliability_tier
        FROM mart.mart_bill_clauses
        WHERE congress = %s
          AND bill_type = %s  -- stored in lower case; this and the version test let the index find the bill
          AND bill_number = %s
          AND version_code IS NOT NULL
        ORDER BY version_code DESC, ordinal ASC
        LIMIT %s
        """,
        (congress, clean_type, clean_number, min(clamped, 40)),
    )
    citations = _safe_fetchall(
        conn,
        """
        SELECT
            chunk_id, version_code, section_number, citation_type,
            raw_citation, normalized_citation, amount_usd, canonical_url, reliability_tier
        FROM mart.mart_bill_clause_citations
        WHERE congress = %s
          AND lower(bill_type) = %s
          AND bill_number = %s
        ORDER BY amount_usd DESC NULLS LAST, citation_type, normalized_citation
        LIMIT %s
        """,
        (congress, clean_type, clean_number, clamped),
    )

    return {
        "status": "resolved",
        "requested": {
            "congress": congress,
            "bill_type": clean_type,
            "bill_number": clean_number,
        },
        "bill": bill,
        "sponsors": sponsors,
        "actions": actions,
        "roll_calls": roll_calls,
        "lobbying": lobbying,
        "lobbying_problem": lobbying_trouble[0] if lobbying_trouble else None,
        "lobbying_links": lobbying_links,
        "clauses": clauses,
        "citations": citations,
        "coverage_notes": list(COVERAGE_NOTES),
    }


LOBBYING_NOTES = (
    "These are the reports whose text names this bill by number. A report usually names many bills, so its money cannot be divided among them and is not shown here.",
    "The Congress is taken from the year of the report unless the filer wrote it. A report that names this bill in a later Congress is not counted here.",
    "One client can be listed more than once: the Senate gives it a new number for each firm that registers it, and equal names are not proof of one client.",
)


def get_bill_lobbying(conn: ReadOnlyConnection, bill_id: str, *, limit: int = 50) -> dict[str, Any]:
    """Return who lobbied on one bill: how many reports, clients and firms in all, and the clients and firms with the most reports."""
    totals = _safe_fetchone(
        conn,
        """
        SELECT count(DISTINCT filing_uuid) AS reports, count(DISTINCT client_organization_id) AS clients,
               count(DISTINCT registrant_organization_id) AS firms, min(posted_on) AS first_posted, max(posted_on) AS last_posted,
               count(DISTINCT filing_uuid) FILTER (WHERE earlier_law_congress IS NOT NULL) AS doubtful_reports,
               max(earlier_law_congress) AS earlier_law_congress
        FROM mart.mart_lobbying_bill_links WHERE bill_id = %s
        """,
        (bill_id,),
    )

    def most(column: str) -> list[dict[str, Any]]:
        # the names are looked up after the cut: a large bill has thousands of clients
        return _safe_fetchall(
            conn,
            f"""
            WITH top AS MATERIALIZED (
                SELECT {column} AS organization_id, count(DISTINCT filing_uuid) AS reports, min(filing_year) AS first_year, max(filing_year) AS last_year
                FROM mart.mart_lobbying_bill_links WHERE bill_id = %s AND {column} IS NOT NULL
                GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT %s
            )
            SELECT top.*, o.name FROM top LEFT JOIN core.organization o USING (organization_id) ORDER BY top.reports DESC, o.name
            """,
            (bill_id, limit),
        )

    return {"totals": totals, "top_clients": most("client_organization_id"), "top_firms": most("registrant_organization_id"), "notes": list(LOBBYING_NOTES)}


def get_bill_timeline(
    conn: ReadOnlyConnection,
    bill_id: str,
    *,
    kinds: list[str] | None = None,
    limit: int = 10000,
) -> dict[str, Any]:
    """Return the dated steps of one bill, federal or state, oldest first, without the lines that only repeat another."""
    try:
        key = uuid.UUID(str(bill_id))
    except ValueError:
        raise ValueError("bill_id must be the bill's identifier (a UUID), as the bill dossier gives it.") from None
    unknown = sorted(set(kinds or ()) - set(TIMELINE_KINDS))
    if unknown:
        raise ValueError(f"Unknown kind of step: {', '.join(unknown)}. Known: {', '.join(TIMELINE_KINDS)}.")
    clamped = _clamp_limit(limit, default=10000, maximum=10000)
    steps = _safe_fetchall(
        conn,
        """
        SELECT
            occurred_on, occurred_at, kind, chamber, description, action_code, roll_call_id, result,
            yea_total, nay_total, amendment_type, amendment_number, url, source_table
        FROM mart.mart_bill_timeline
        WHERE bill_id = %s AND NOT is_repeat AND (%s::text[] IS NULL OR kind = ANY(%s::text[]))
        ORDER BY occurred_on NULLS LAST, kind_order, step_order
        LIMIT %s
        """,
        (key, kinds or None, kinds or None, clamped + 1),
    )
    return {"bill_id": str(key), "steps": steps[:clamped], "more": len(steps) > clamped, "notes": list(TIMELINE_NOTES)}


def get_amendment_words(conn: ReadOnlyConnection, congress: int, number: str, *, limit: int = 20000) -> dict[str, Any]:
    """Return the words of one Senate amendment as the Congressional Record prints them: one entry per printed version, each cut at ``limit`` characters."""
    clean = (number or "").strip()
    if not re.fullmatch(r"[1-9]\d{0,4}", clean):
        raise ValueError("A Senate amendment is named by its number, for example 5194.")
    clamped = _clamp_limit(limit, default=20000, maximum=200000)
    rows = _safe_fetchall(
        conn,
        """
        SELECT entry, page_key, layout, shared_with, doubtful, left(words, %s) AS words, length(words) AS characters
        FROM core.amendment_words WHERE amendment_congress = %s AND amendment_type = 'SAMDT' AND amendment_number = %s ORDER BY entry
        """,
        (clamped, congress, clean),
    )
    for row in rows:
        page = re.fullmatch(r"(CREC-\d{4}-\d\d-\d\d)-[\w-]+", row["page_key"])
        row["url"] = f"https://www.govinfo.gov/content/pkg/{page[1]}/html/{page[0]}.htm" if page else None
        row["notes"] = [text for text, holds in (
            ("The Record prints this text once for a group of amendments.", bool(row["shared_with"])),
            ("The end is uncertain: this text may run on into the next amendment.", bool(row["doubtful"])),
            (f"Only the first {clamped:,} of {row['characters'] or 0:,} characters are shown. The Record has the rest.", (row["characters"] or 0) > clamped),
        ) if holds]
    held = [row for row in rows if row["words"] is not None]
    # an amendment without a row was not looked for; for one with an empty row the issue of that day does not show the words, or was not held
    return {"congress": congress, "amendment_number": clean, "status": "held" if held else "not_found" if rows else "not_loaded", "versions": held or rows}


LAW_NOTES = (
    "Sections are those of the current U.S. Code whose source credit names this law, however small its change. A section that was later repealed or left out of the Code is not listed.",
    "Rules are those since 1994 that change a part of the federal regulations whose authority line names this law. The line covers the whole part, so a rule may rest on another law it names.",
    "Most authority lines name sections of the Code and not the law. Regulations that cite a section this law created are listed apart. Their rules are not counted: one part, such as the income tax regulations, can hold hundreds of rules that have nothing to do with the law.",
    "A law created a section if it is the oldest law in the section's source credit. A law that wrote a whole title of the Code anew counts as the creator of its sections. Sections it only amended, citations of a whole range of sections, and citations of a note under a section, which can come from another law, are left out.",
    "A part that cited the same section number before the law is left out, because an older section had that number. Editions before 1996 are not held, so this cannot be checked for older laws.",
)


def get_law_effects(conn: ReadOnlyConnection, law_number: str, *, limit: int = 50) -> dict[str, Any]:
    """Return what one public law did: the sections of the U.S. Code whose credit names it, and the regulations and rules that name it as their authority, and the regulations that cite a section it created."""
    law = (law_number or "").strip()
    if not re.fullmatch(r"[1-9]\d{0,2}-[1-9]\d{0,3}", law):
        raise ValueError("A public law is its Congress and number, for example 111-148.")
    clamped = _clamp_limit(limit, default=50, maximum=200)
    sections = _safe_fetchall(
        conn,
        """
        SELECT l.usc_identifier, s.title AS usc_title, s.number AS usc_section, s.heading, l.role, l.statute_page
        FROM mart.mart_code_section_law l
        LEFT JOIN core.us_code_section s ON s.edition = l.edition AND s.identifier = l.usc_identifier
        WHERE l.public_law = %s
        ORDER BY nullif(regexp_replace(s.title, '[^0-9]', '', 'g'), '')::int, nullif(substring(s.number FROM '[0-9]+'), '')::int, s.number, l.usc_identifier
        """,
        (law,),
    )
    # The parts of the regulations whose authority line names the law, in any edition
    named = """
        WITH part AS (
            SELECT DISTINCT a.cfr_title, a.cfr_part, a.edition FROM mart.mart_authority_citation c JOIN mart.mart_regulation_authority a USING (authority_id) WHERE c.public_law = %s
        )
    """
    parts = _safe_fetchall(
        conn,
        named + """
        SELECT p.cfr_title, p.cfr_part, min(p.edition) AS first_edition, max(p.edition) AS last_edition,
            (SELECT min(a.heading) FROM mart.mart_regulation_authority a WHERE a.cfr_title = p.cfr_title AND a.cfr_part = p.cfr_part AND a.edition = max(p.edition) AND a.unit = 'part') AS heading
        FROM part p GROUP BY 1, 2 ORDER BY 1, 2
        """,
        (law,),
    )
    # Parts that cite a section the law created. A range such as "42 U.S.C. 7401-7521" takes in later sections by accident, a note under a section can come from another law, and a part that cited the number before the law means an older section.
    by_section = _safe_fetchall(
        conn,
        """
        WITH mine AS MATERIALIZED (
            SELECT DISTINCT usc_identifier, coalesce(law_date, act_date) AS made_on FROM mart.mart_code_section_law WHERE public_law = %s AND role = 'wrote'
        ),
        made AS MATERIALIZED (
            SELECT m.* FROM mine m WHERE NOT EXISTS (
                SELECT 1 FROM mart.mart_code_section_law o WHERE o.usc_identifier = m.usc_identifier AND o.role = 'wrote' AND coalesce(o.law_date, o.act_date) < m.made_on)
        ),
        cited AS (
            SELECT a.cfr_title, a.cfr_part, m.usc_identifier, min(c.usc_title || ' U.S.C. ' || c.usc_section) AS section, min(a.edition) AS first_edition, max(a.edition) AS last_edition
            FROM made m
            JOIN mart.mart_authority_citation c ON c.usc_identifier = m.usc_identifier AND c.form IN ('single', 'act')
            JOIN mart.mart_regulation_authority a USING (authority_id)
            WHERE a.cfr_part IS NOT NULL
            GROUP BY 1, 2, 3 HAVING min(a.revised_on) >= min(m.made_on)
        ),
        part AS (
            SELECT cfr_title, cfr_part, min(first_edition) AS first_edition, max(last_edition) AS last_edition, array_agg(section ORDER BY section) AS sections FROM cited GROUP BY 1, 2
        )
        SELECT p.*, (SELECT min(a.heading) FROM mart.mart_regulation_authority a WHERE a.cfr_title = p.cfr_title AND a.cfr_part = p.cfr_part AND a.edition = p.last_edition AND a.unit = 'part') AS heading
        FROM part p ORDER BY 1, 2
        """,
        (law,),
    )
    rules = _safe_fetchall(
        conn,
        named + """,
        document AS (
            SELECT r.publication_date, r.document_number, r.document_type, array_agg(DISTINCT r.cfr_title || ' CFR ' || r.cfr_part) AS parts
            FROM part JOIN mart.mart_rule_authority_edition r USING (cfr_title, cfr_part, edition) GROUP BY 1, 2, 3
        ),
        newest AS (  -- titles are read only for the rules shown
            SELECT d.*, count(*) OVER () AS total, count(*) FILTER (WHERE d.document_type = 'Rule') OVER () AS total_final
            FROM document d ORDER BY d.publication_date DESC, d.document_number LIMIT %s
        )
        SELECT n.*, f.title, f.html_url FROM newest n LEFT JOIN core.federal_register_document f USING (publication_date, document_number)
        ORDER BY n.publication_date DESC, n.document_number
        """,
        (law, clamped),
    )
    totals = {"documents": rules[0]["total"], "final_rules": rules[0]["total_final"]} if rules else {"documents": 0, "final_rules": 0}
    return {"law_number": law, "sections": sections, "regulations": parts, "regulations_by_section": by_section, "rules": [{k: v for k, v in r.items() if k not in ("total", "total_final")} for r in rules],
            "rule_totals": totals, "notes": list(LAW_NOTES)}


def get_member_report_card(conn: ReadOnlyConnection, bioguide: str, *, congress: int | None = None) -> dict[str, Any]:
    """Return a member's approved report card measures, one entry per Congress and chamber served, newest first. No total, grade or rank."""
    key = (bioguide or "").strip().upper()
    if not re.fullmatch(r"[A-Z]\d{6}", key):
        raise ValueError("A BioGuide id is one letter and six digits, for example P000197. Names are not accepted.")
    rows = _safe_fetchall(
        conn,
        """
        SELECT c.full_name, c.congress, c.chamber, c.party, to_jsonb(c)->>'also_listed_as' AS also_listed_as, c.state, c.measure, c.unit, c.numerator, c.denominator, c.value,
            c.peer_median, c.peer_members, c.comparison, c.fec_candidate_id, c.election_cycle, c.reliability_tier, c.metric_version
        FROM core.person_identifier i
        JOIN mart.mart_member_report_card c ON c.person_id = i.person_id
        WHERE i.namespace = 'bioguide' AND i.external_id = %s AND (%s::int IS NULL OR c.congress = %s::int)
        ORDER BY c.congress DESC, c.chamber, c.fec_candidate_id NULLS FIRST, c.measure_order
        """,
        (key, congress, congress),
    )
    seats: dict[tuple[int, str], dict[str, Any]] = {}
    for row in rows:
        seat = seats.setdefault((row["congress"], row["chamber"]), {
            **{k: row[k] for k in ("congress", "chamber", "party", "state")}, "notes": card_notes(row["chamber"], row["congress"], row["party"], row["also_listed_as"]), "measures": [],
        })
        measure = {k: v for k, v in row.items() if k not in ("full_name", "congress", "chamber", "party", "also_listed_as", "state")}
        seat["measures"].append({**measure, "label": CARD_LABELS[row["measure"]], "why_not_compared": NOT_COMPARED.get(row["comparison"]) or None})
    return {"bioguide": key, "full_name": rows[0]["full_name"] if rows else None, "seats": list(seats.values())}


def get_state_bill_dossier(
    conn: ReadOnlyConnection,
    jurisdiction: str,
    legislative_session: str,
    bill_type: str,
    bill_number: str,
    *,
    limit: int = 100,
) -> dict[str, Any]:
    """Return a state/territory bill dossier with sponsors, actions, governor actions, and votes."""
    clean_jur = (jurisdiction or "").strip().lower()
    clean_session = (legislative_session or "").strip()
    clean_type = re.sub(r"[^a-z]", "", (bill_type or "").lower())
    clean_number = str(bill_number or "").strip()
    if not clean_jur or clean_jur == "us" or not clean_session or not clean_type or not clean_number:
        raise ValueError(
            "Non-federal jurisdiction, legislative_session, bill_type, and bill_number are required."
        )
    clamped = _clamp_limit(limit, default=100, maximum=250)

    bill = _safe_fetchone(
        conn,
        """
        SELECT
            b.bill_id,
            b.jurisdiction,
            b.legislative_session,
            b.bill_type,
            b.bill_number,
            b.title,
            b.introduced_date,
            b.latest_action_date,
            b.latest_action,
            (SELECT count(*) FROM core.bill_sponsorship sp
              WHERE sp.bill_id = b.bill_id AND sp.role = 'sponsor') AS sponsor_count,
            (SELECT count(*) FROM core.bill_sponsorship sp
              WHERE sp.bill_id = b.bill_id AND sp.role = 'cosponsor') AS cosponsor_count,
            (SELECT count(*) FROM core.roll_call rc WHERE rc.bill_id = b.bill_id) AS linked_roll_call_count,
            'established'::text AS reliability_tier
        FROM core.bill b
        WHERE b.jurisdiction = %s  -- stored in lower case; lower() here would bypass the index
          AND b.legislative_session = %s
          AND lower(b.bill_type) = %s
          AND b.bill_number = %s
        LIMIT 1
        """,
        (clean_jur, clean_session, clean_type, clean_number),
    )
    if bill is None:
        return {
            "status": "unresolved",
            "requested": {
                "jurisdiction": clean_jur,
                "legislative_session": clean_session,
                "bill_type": clean_type,
                "bill_number": clean_number,
            },
            "bill": None,
            "sponsors": [],
            "governor_actions": [],
            "actions": [],
            "roll_calls": [],
            "coverage_notes": list(COVERAGE_NOTES),
        }

    bill_id = bill["bill_id"]
    sponsors = _safe_fetchall(
        conn,
        """
        SELECT DISTINCT ON (bs.member_namespace, bs.member_external_id, bs.role)
            bs.person_id,
            bs.member_namespace,
            bs.member_external_id,
            bs.role,
            p.full_name
        FROM core.bill_sponsorship bs
        LEFT JOIN core.person p ON p.person_id = bs.person_id
        WHERE bs.bill_id = %s
        ORDER BY bs.member_namespace, bs.member_external_id, bs.role
        LIMIT %s
        """,
        (bill_id, clamped),
    )
    sponsors.sort(key=lambda r: (0 if r.get("role") == "sponsor" else 1, r.get("full_name") or ""))

    governor_actions = _safe_fetchall(
        conn,
        """
        SELECT
            bill_action_id, action_date, action_category, classification,
            description, source_artifact_id, metric_version
        FROM mart.mart_governor_bill_actions
        WHERE bill_id = %s
        ORDER BY action_date DESC NULLS LAST
        LIMIT %s
        """,
        (bill_id, min(clamped, 50)),
    )
    actions = _safe_fetchall(
        conn,
        """
        SELECT bill_action_id, action_date, description, classification
        FROM core.bill_action
        WHERE bill_id = %s
        ORDER BY action_date DESC NULLS LAST, source_ordinal DESC NULLS LAST
        LIMIT %s
        """,
        (bill_id, min(clamped, 100)),
    )
    roll_calls = _safe_fetchall(
        conn,
        """
        SELECT roll_call_id, chamber, external_id, occurred_at, question, result
        FROM core.roll_call
        WHERE bill_id = %s
        ORDER BY occurred_at DESC NULLS LAST
        LIMIT %s
        """,
        (bill_id, min(clamped, 50)),
    )

    return {
        "status": "resolved",
        "requested": {
            "jurisdiction": clean_jur,
            "legislative_session": clean_session,
            "bill_type": clean_type,
            "bill_number": clean_number,
        },
        "bill": bill,
        "sponsors": sponsors,
        "governor_actions": governor_actions,
        "actions": actions,
        "roll_calls": roll_calls,
        "coverage_notes": list(COVERAGE_NOTES),
    }


def get_person_individual_donors(
    conn: ReadOnlyConnection,
    namespace: str,
    external_id: str,
    *,
    cold_root: Path | None = None,
    limit: int = 25,
) -> dict[str, Any]:
    """Summarize cold-tier FEC individual contributions for a politician's linked committees."""
    ns = (namespace or "").strip().lower()
    ext_id = (external_id or "").strip()
    if not ns or not ext_id:
        raise ValueError("namespace and external_id are required.")

    resolved = _safe_fetchone(
        conn,
        "SELECT person_id FROM core.person_identifier WHERE namespace = %s AND external_id = %s",
        (ns, ext_id),
    )
    if resolved is None:
        return {
            "status": "unresolved",
            "requested": {"namespace": ns, "external_id": ext_id},
            "available": False,
            "committee_ids": [],
            "notice": cold_fec.FEC_INDIV_STATUTORY_NOTICE,
            "summary": None,
            "by_cycle": [],
            "top_states": [],
            "top_employers": [],
            "top_occupations": [],
        }

    person_id = resolved["person_id"]
    rows = _safe_fetchall(
        conn,
        """
        SELECT DISTINCT committee_id
        FROM mart.mart_member_fec_committees
        WHERE person_id = %s
        ORDER BY committee_id
        """,
        (person_id,),
    )
    committee_ids = [str(r["committee_id"]) for r in rows if r.get("committee_id")]
    donor_data = cold_fec.get_committee_individual_donors(
        committee_ids, cold_root=cold_root, limit=limit
    )
    return {
        "status": "resolved",
        "requested": {"namespace": ns, "external_id": ext_id},
        "person_id": person_id,
        **donor_data,
    }
