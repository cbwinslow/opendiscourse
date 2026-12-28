#!/usr/bin/env python3
"""Read-only PostgreSQL warehouse audit for OpenDiscourse.

Inspects extensions, primary keys, unindexed foreign keys, risky column data
types (leading-zero codes stored as integers, dates stored as text, varchar/char
usage), TimescaleDB hypertables, large tables, ``ingest.artifact`` status
reconciliation, and latest ``ingest.data_check`` results.

Always opens a read-only transaction with a bounded ``statement_timeout`` so it
is safe to run alongside live ingestion jobs.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from typing import Any

DEFAULT_DSN = "postgresql:///opendiscourse?port=5434"
DEFAULT_TIMEOUT_MS = 15_000

WAREHOUSE_SCHEMAS = ("core", "fact", "catalog", "ingest", "stage")
ALL_AUDIT_SCHEMAS = (*WAREHOUSE_SCHEMAS, "treasury")

# Columns whose names match our code/date regexes but are legitimately numeric
# or intentionally preserved as raw text alongside a typed column.
NUMERIC_CODE_ALLOWLIST: frozenset[tuple[str, str, str]] = frozenset(
    {
        ("core", "roll_call", "not_voting_total"),
        ("core", "roll_call_party_total", "not_voting_total"),
        ("fact", "cbp_district_estimate", "naics_vintage"),
        ("fact", "cvap_estimate", "voting_age_estimate"),
        ("fact", "cvap_estimate", "voting_age_moe"),
        ("fact", "epa_tri_record", "reporting_year"),
        ("fact", "epa_tri_snapshot", "reporting_year"),
        ("fact", "finance_history", "hunting_and_fishing_license"),
        ("fact", "lodes_district_measure", "blocks"),
        ("fact", "zip_geography_anchor", "zcta_vintage"),
        ("ingest", "run_target", "rows_existing"),
        ("treasury", "auctions_query", "nlp_reporting_threshold"),
        ("treasury", "treasury_securities_auctions_v2", "nlp_reporting_threshold"),
    }
)

TEXT_DATE_ALLOWLIST: frozenset[tuple[str, str, str]] = frozenset(
    {
        ("fact", "fec_individual_contribution", "transaction_date_text"),
        ("fact", "fec_individual_item", "transaction_date_text"),
    }
)

NUMERIC_CODE_RE = re.compile(
    r"(zip|postal|fips|geoid|zcta|tract|block|tin|ein|cik|cusip|naics|sic|"
    r"phone|ssn|routing|account_no|district_code|state_code|county_code|"
    r"agency_code|function_code)",
    re.IGNORECASE,
)

TEXT_DATE_RE = re.compile(
    r"(_date$|_at$|_dt$|date_of_|birth_date|death_date|filed_date|transaction_date)",
    re.IGNORECASE,
)

RECOMMENDED_PRELOAD = ("timescaledb", "pg_stat_statements")

RECOMMENDED_PGDG_PACKAGES = (
    "postgresql-17-hypopg",
    "postgresql-17-repack",
    "postgresql-17-partman",
    "postgresql-17-rum",
    "postgresql-17-h3",
    "postgresql-17-roaringbitmap",
    "postgresql-17-tdigest",
    "postgresql-17-first-last-agg",
    "postgresql-17-periods",
    "postgresql-17-age",
)


@dataclass
class AuditReport:
    """Structured result returned by :func:`run_audit`."""

    database_size: str = ""
    shared_preload_libraries: list[str] = field(default_factory=list)
    missing_preload_extensions: list[str] = field(default_factory=list)
    installed_extensions: list[dict[str, str]] = field(default_factory=list)
    hypertables: list[dict[str, Any]] = field(default_factory=list)
    schema_sizes: list[dict[str, Any]] = field(default_factory=list)
    large_tables_gt_10gb: list[dict[str, Any]] = field(default_factory=list)
    missing_pks_warehouse: list[dict[str, str]] = field(default_factory=list)
    missing_pks_treasury_count: int = 0
    unindexed_fk_count: int = 0
    varchar_or_char_column_count: int = 0
    numeric_code_candidates: list[dict[str, str]] = field(default_factory=list)
    text_date_candidates: list[dict[str, str]] = field(default_factory=list)
    artifact_status_counts: dict[str, int] = field(default_factory=dict)
    artifact_non_loaded_top: list[dict[str, Any]] = field(default_factory=list)
    data_check_summary: dict[str, int] = field(default_factory=dict)
    data_check_non_pass: list[dict[str, Any]] = field(default_factory=list)
    top_slow_queries: list[dict[str, Any]] = field(default_factory=list)
    recommended_pgdg_packages: list[str] = field(
        default_factory=lambda: list(RECOMMENDED_PGDG_PACKAGES)
    )

    def has_actionable_issues(self) -> bool:
        """Return True when high-signal audit findings need attention."""
        return bool(
            self.missing_preload_extensions
            or self.missing_pks_warehouse
            or self.varchar_or_char_column_count > 0
            or self.numeric_code_candidates
            or self.text_date_candidates
            or self.data_check_summary.get("fail", 0) > 0
            or self.data_check_summary.get("could_not_run", 0) > 0
        )


def classify_numeric_code_columns(
    rows: list[tuple[str, str, str, str]],
) -> list[dict[str, str]]:
    """Filter integer/numeric columns that risk stripping leading zeroes."""
    flagged: list[dict[str, str]] = []
    for schema, table, col, dtype in rows:
        if (schema, table, col) in NUMERIC_CODE_ALLOWLIST:
            continue
        if NUMERIC_CODE_RE.search(col):
            flagged.append(
                {"schema": schema, "table": table, "column": col, "data_type": dtype}
            )
    return flagged


def classify_text_date_columns(
    rows: list[tuple[str, str, str, str]],
) -> list[dict[str, str]]:
    """Filter text columns whose names suggest typed dates or timestamps."""
    flagged: list[dict[str, str]] = []
    for schema, table, col, dtype in rows:
        if (schema, table, col) in TEXT_DATE_ALLOWLIST:
            continue
        if TEXT_DATE_RE.search(col):
            flagged.append(
                {"schema": schema, "table": table, "column": col, "data_type": dtype}
            )
    return flagged


def find_missing_preload_libraries(current_setting: str) -> list[str]:
    """Return recommended ``shared_preload_libraries`` entries not yet active."""
    active = {item.strip() for item in current_setting.split(",") if item.strip()}
    return [lib for lib in RECOMMENDED_PRELOAD if lib not in active]


def run_audit(dsn: str, timeout_ms: int = DEFAULT_TIMEOUT_MS) -> AuditReport:
    """Execute read-only audit queries against PostgreSQL."""
    import psycopg

    report = AuditReport()
    with psycopg.connect(dsn, autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute(f"SET LOCAL statement_timeout = {int(timeout_ms)}")

            cur.execute("SELECT pg_size_pretty(pg_database_size(current_database()))")
            report.database_size = cur.fetchone()[0]

            cur.execute("SHOW shared_preload_libraries")
            preload_raw = cur.fetchone()[0] or ""
            report.shared_preload_libraries = [
                x.strip() for x in preload_raw.split(",") if x.strip()
            ]
            report.missing_preload_extensions = find_missing_preload_libraries(
                preload_raw
            )

            cur.execute(
                "SELECT extname, extversion FROM pg_extension ORDER BY extname"
            )
            report.installed_extensions = [
                {"name": name, "version": version} for name, version in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT hypertable_schema, hypertable_name, num_chunks, compression_enabled
                FROM timescaledb_information.hypertables
                ORDER BY hypertable_schema, hypertable_name
                """
            )
            report.hypertables = [
                {
                    "schema": s,
                    "table": t,
                    "num_chunks": chunks,
                    "compression_enabled": bool(comp),
                }
                for s, t, chunks, comp in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT schemaname,
                       count(*) AS tables,
                       pg_size_pretty(sum(pg_total_relation_size(
                           quote_ident(schemaname) || '.' || quote_ident(tablename)
                       ))) AS total_size
                FROM pg_tables
                WHERE schemaname NOT IN (
                    'pg_catalog','information_schema','_timescaledb_internal',
                    '_timescaledb_catalog','_timescaledb_config','_timescaledb_cache'
                )
                GROUP BY schemaname
                ORDER BY sum(pg_total_relation_size(
                    quote_ident(schemaname) || '.' || quote_ident(tablename)
                )) DESC
                """
            )
            report.schema_sizes = [
                {"schema": s, "tables": cnt, "total_size": sz}
                for s, cnt, sz in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT schemaname, relname,
                       pg_size_pretty(pg_total_relation_size(relid)) AS total_size,
                       pg_total_relation_size(relid) AS bytes
                FROM pg_stat_user_tables
                WHERE schemaname = ANY(%s)
                  AND relname NOT LIKE '_hyper_%%'
                  AND pg_total_relation_size(relid) >= 10::bigint * 1024 * 1024 * 1024
                ORDER BY pg_total_relation_size(relid) DESC
                """,
                (list(WAREHOUSE_SCHEMAS),),
            )
            report.large_tables_gt_10gb = [
                {"schema": s, "table": t, "total_size": sz, "bytes": b}
                for s, t, sz, b in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT t.table_schema, t.table_name
                FROM information_schema.tables t
                LEFT JOIN information_schema.table_constraints tc
                  ON tc.table_schema = t.table_schema
                 AND tc.table_name = t.table_name
                 AND tc.constraint_type = 'PRIMARY KEY'
                WHERE t.table_schema = ANY(%s)
                  AND t.table_type = 'BASE TABLE'
                  AND t.table_name NOT LIKE '_hyper_%%'
                  AND tc.constraint_name IS NULL
                ORDER BY t.table_schema, t.table_name
                """,
                (list(WAREHOUSE_SCHEMAS),),
            )
            report.missing_pks_warehouse = [
                {"schema": s, "table": t} for s, t in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT count(*)
                FROM information_schema.tables t
                LEFT JOIN information_schema.table_constraints tc
                  ON tc.table_schema = t.table_schema
                 AND tc.table_name = t.table_name
                 AND tc.constraint_type = 'PRIMARY KEY'
                WHERE t.table_schema = 'treasury'
                  AND t.table_type = 'BASE TABLE'
                  AND tc.constraint_name IS NULL
                """
            )
            report.missing_pks_treasury_count = int(cur.fetchone()[0])

            cur.execute(
                """
                WITH fks AS (
                  SELECT conrelid, conkey
                  FROM pg_constraint
                  WHERE contype = 'f'
                    AND connamespace IN (
                        SELECT oid FROM pg_namespace WHERE nspname = ANY(%s)
                    )
                )
                SELECT count(*)
                FROM fks
                WHERE NOT EXISTS (
                  SELECT 1 FROM pg_index i
                  WHERE i.indrelid = fks.conrelid
                    AND (i.indkey::int2[])[0:array_length(fks.conkey,1)-1] = fks.conkey
                )
                """,
                (list(WAREHOUSE_SCHEMAS),),
            )
            report.unindexed_fk_count = int(cur.fetchone()[0])

            cur.execute(
                """
                SELECT count(*)
                FROM information_schema.columns c
                JOIN information_schema.tables t
                  ON c.table_schema = t.table_schema AND c.table_name = t.table_name
                WHERE c.table_schema = ANY(%s)
                  AND t.table_type = 'BASE TABLE'
                  AND c.table_name NOT LIKE '_hyper_%%'
                  AND c.data_type IN ('character varying', 'character')
                """,
                (list(ALL_AUDIT_SCHEMAS),),
            )
            report.varchar_or_char_column_count = int(cur.fetchone()[0])

            cur.execute(
                """
                SELECT table_schema, table_name, column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = ANY(%s)
                  AND table_name NOT LIKE '_hyper_%%'
                  AND data_type IN ('integer','bigint','smallint','numeric','double precision','real')
                ORDER BY table_schema, table_name, column_name
                """,
                (list(ALL_AUDIT_SCHEMAS),),
            )
            report.numeric_code_candidates = classify_numeric_code_columns(
                cur.fetchall()
            )

            cur.execute(
                """
                SELECT table_schema, table_name, column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = ANY(%s)
                  AND table_name NOT LIKE '_hyper_%%'
                  AND data_type IN ('text','character varying','character')
                ORDER BY table_schema, table_name, column_name
                """,
                (list(ALL_AUDIT_SCHEMAS),),
            )
            report.text_date_candidates = classify_text_date_columns(cur.fetchall())

            cur.execute(
                "SELECT status, count(*) FROM ingest.artifact GROUP BY status ORDER BY 2 DESC"
            )
            report.artifact_status_counts = {
                str(status): int(cnt) for status, cnt in cur.fetchall()
            }

            cur.execute(
                """
                SELECT dataset_id, status, count(*)
                FROM ingest.artifact
                WHERE status <> 'loaded'
                GROUP BY dataset_id, status
                ORDER BY count(*) DESC
                LIMIT 15
                """
            )
            report.artifact_non_loaded_top = [
                {"dataset_id": d, "status": s, "count": int(c)}
                for d, s, c in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT status, count(*)
                FROM (
                  SELECT DISTINCT ON (check_id) check_id, status
                  FROM ingest.data_check
                  ORDER BY check_id, checked_at DESC
                ) t
                GROUP BY status
                ORDER BY count(*) DESC
                """
            )
            report.data_check_summary = {
                str(status): int(cnt) for status, cnt in cur.fetchall()
            }

            cur.execute(
                """
                SELECT check_id, dataset_id, status, problem_count, checked_at::date::text
                FROM (
                  SELECT DISTINCT ON (check_id) check_id, dataset_id, status, problem_count, checked_at
                  FROM ingest.data_check
                  ORDER BY check_id, checked_at DESC
                ) t
                WHERE status <> 'pass'
                ORDER BY status, dataset_id, check_id
                """
            )
            report.data_check_non_pass = [
                {
                    "check_id": cid,
                    "dataset_id": did,
                    "status": st,
                    "problem_count": int(pc or 0),
                    "checked_at": dt,
                }
                for cid, did, st, pc, dt in cur.fetchall()
            ]

            if any(ext["name"] == "pg_stat_statements" for ext in report.installed_extensions):
                cur.execute(
                    """
                    SELECT calls,
                           round(total_exec_time::numeric, 1)::float8 AS total_ms,
                           round(mean_exec_time::numeric, 1)::float8 AS mean_ms,
                           left(regexp_replace(query, E'\\s+', ' ', 'g'), 120) AS query
                    FROM pg_stat_statements
                    WHERE dbid = (SELECT oid FROM pg_database WHERE datname = current_database())
                    ORDER BY total_exec_time DESC
                    LIMIT 15
                    """
                )
                report.top_slow_queries = [
                    {
                        "calls": int(calls),
                        "total_ms": float(total_ms),
                        "mean_ms": float(mean_ms),
                        "query": q,
                    }
                    for calls, total_ms, mean_ms, q in cur.fetchall()
                ]

        conn.rollback()
    return report


def format_report_text(report: AuditReport) -> str:
    """Render an :class:`AuditReport` as concise human-readable text."""
    lines: list[str] = [
        f"OpenDiscourse DB Audit — size: {report.database_size}",
        f"Extensions installed: {len(report.installed_extensions)}",
        f"shared_preload_libraries: {', '.join(report.shared_preload_libraries) or '(none)'}",
    ]
    if report.missing_preload_extensions:
        lines.append(
            f"Missing preload libraries: {', '.join(report.missing_preload_extensions)}"
        )
    lines.append(f"TimescaleDB hypertables: {len(report.hypertables)}")
    for ht in report.hypertables:
        lines.append(
            f"  - {ht['schema']}.{ht['table']}: {ht['num_chunks']} chunks "
            f"(compression={ht['compression_enabled']})"
        )
    lines.append(
        f"Missing PKs (warehouse): {len(report.missing_pks_warehouse)} | "
        f"(treasury): {report.missing_pks_treasury_count}"
    )
    for tbl in report.missing_pks_warehouse:
        lines.append(f"  - {tbl['schema']}.{tbl['table']}")
    lines.append(f"Unindexed FKs (warehouse): {report.unindexed_fk_count}")
    lines.append(f"varchar/char columns: {report.varchar_or_char_column_count}")
    lines.append(
        f"Numeric code candidates (after allowlist): {len(report.numeric_code_candidates)}"
    )
    for col in report.numeric_code_candidates:
        lines.append(
            f"  - {col['schema']}.{col['table']}.{col['column']} ({col['data_type']})"
        )
    lines.append(
        f"Text date candidates (after allowlist): {len(report.text_date_candidates)}"
    )
    for col in report.text_date_candidates:
        lines.append(
            f"  - {col['schema']}.{col['table']}.{col['column']} ({col['data_type']})"
        )
    lines.append(
        "Artifacts: "
        + ", ".join(f"{k}={v}" for k, v in report.artifact_status_counts.items())
    )
    lines.append(
        "Data checks: "
        + ", ".join(f"{k}={v}" for k, v in report.data_check_summary.items())
    )
    for chk in report.data_check_non_pass:
        lines.append(
            f"  - [{chk['status']}] {chk['dataset_id']} / {chk['check_id']} "
            f"(problems={chk['problem_count']}, checked={chk['checked_at']})"
        )
    if report.top_slow_queries:
        lines.append(f"Top slow queries (pg_stat_statements): {len(report.top_slow_queries)}")
        for row in report.top_slow_queries[:5]:
            lines.append(
                f"  - {row['total_ms']:.1f}ms total ({row['calls']} calls, "
                f"{row['mean_ms']:.1f}ms avg): {row['query']}"
            )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dsn",
        default=os.environ.get("OPENDISCOURSE_DATABASE_URL", DEFAULT_DSN),
        help="PostgreSQL connection string (default: %(default)s).",
    )
    parser.add_argument(
        "--timeout-ms",
        type=int,
        default=DEFAULT_TIMEOUT_MS,
        help="Per-statement timeout in milliseconds (default: %(default)s).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON instead of human-readable text.",
    )
    parser.add_argument(
        "--fail-on-issues",
        action="store_true",
        help="Exit non-zero if actionable audit issues are found.",
    )
    args = parser.parse_args(argv)

    report = run_audit(args.dsn, timeout_ms=args.timeout_ms)
    if args.json:
        print(json.dumps(asdict(report), indent=2))
    else:
        print(format_report_text(report))

    if args.fail_on_issues and report.has_actionable_issues():
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
