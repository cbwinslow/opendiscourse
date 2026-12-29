#!/usr/bin/env python3
"""Conservative dry-run/apply reconciliation for ``ingest.artifact``.

Many newer loaders wrote verified rows into PostgreSQL without transitioning
their retained ``ingest.artifact`` rows from ``status = 'downloaded'`` to
``'loaded'``. This script checks explicit per-dataset verification rules
(live row count >= minimum AND passing latest ``ingest.data_check`` when
configured) and prints what would change in ``--dry-run`` mode (the default).

Only pass ``--apply`` after reviewing the dry-run summary. Never touches
``failed``, ``skipped``, or already-``loaded`` rows, and never includes
incomplete datasets (such as ``census.decennial`` 2000 SF1).
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass

DEFAULT_DSN = "postgresql:///opendiscourse?port=5434"


@dataclass(frozen=True)
class ReconciliationRule:
    """Explicit verification rule required before marking a dataset loaded."""

    dataset_id: str
    target_table: str
    min_rows: int
    required_passing_checks: tuple[str, ...] = ()


# Only datasets with verified full loads live in Postgres belong here.
VERIFIED_RULES: tuple[ReconciliationRule, ...] = (
    ReconciliationRule(
        dataset_id="cbo.open_data",
        target_table="fact.cbo_open_data_observation",
        min_rows=900_000,
        required_passing_checks=("cbo-open-data-complete",),
    ),
    ReconciliationRule(
        dataset_id="doj.fara",
        target_table="fact.doj_fara_document",
        min_rows=150_000,
        required_passing_checks=("doj-fara-complete",),
    ),
    ReconciliationRule(
        dataset_id="epa.cases",
        target_table="fact.epa_case_enforcement",
        min_rows=130_000,
        required_passing_checks=("epa-cases-complete",),
    ),
    ReconciliationRule(
        dataset_id="epa.sdwa",
        target_table="fact.epa_sdwa_violation",
        min_rows=15_000_000,
        required_passing_checks=("epa-sdwa-complete",),
    ),
    ReconciliationRule(
        dataset_id="epa.tri",
        target_table="fact.epa_tri_record",
        min_rows=500_000,
        required_passing_checks=("epa-tri-complete",),
    ),
    ReconciliationRule(
        dataset_id="disclosures.senate_trades",
        target_table="fact.senate_trade",
        min_rows=16_000,
        required_passing_checks=("senate-trades-match-count",),
    ),
    ReconciliationRule(
        dataset_id="fbi.crime",
        target_table="fact.fbi_crime_monthly",
        min_rows=200_000,
        required_passing_checks=("fbi-crime-complete",),
    ),
    ReconciliationRule(
        dataset_id="census.acs_5_bulk",
        target_table="fact.acs_area_table",
        min_rows=25_000,
        required_passing_checks=(
            "area-tables-complete",
            "area-places-linked",
            "area-values-match-list",
        ),
    ),
    ReconciliationRule(
        dataset_id="census.lehd_lodes",
        target_table="fact.lodes_district_measure",
        min_rows=800_000,
        required_passing_checks=("jobs-every-state",),
    ),
)


def evaluate_rule(
    rule: ReconciliationRule,
    *,
    downloaded_count: int,
    target_rows: int,
    check_statuses: dict[str, str],
) -> tuple[bool, str]:
    """Return ``(eligible, reason)`` for one reconciliation rule."""
    if downloaded_count <= 0:
        return False, "no downloaded artifacts"
    if target_rows < rule.min_rows:
        return False, f"row count {target_rows:,} < required {rule.min_rows:,}"
    failing = [
        f"{cid}={check_statuses.get(cid, 'missing')}"
        for cid in rule.required_passing_checks
        if check_statuses.get(cid) != "pass"
    ]
    if failing:
        return False, f"checks not passing: {', '.join(failing)}"
    return True, f"verified ({target_rows:,} rows, checks pass)"


def main(argv: list[str] | None = None) -> int:
    import psycopg

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dsn",
        default=os.environ.get("OPENDISCOURSE_DATABASE_URL", DEFAULT_DSN),
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply updates inside one transaction (default is read-only dry run).",
    )
    args = parser.parse_args(argv)

    mode = "APPLY" if args.apply else "DRY-RUN"
    total_eligible = 0
    total_updated = 0

    with psycopg.connect(args.dsn, autocommit=False) as conn:
        with conn.cursor() as cur:
            if not args.apply:
                cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("SET LOCAL statement_timeout = 15000")

            cur.execute(
                """
                SELECT DISTINCT ON (check_id) check_id, status
                FROM ingest.data_check
                ORDER BY check_id, checked_at DESC
                """
            )
            check_statuses = {str(cid): str(st) for cid, st in cur.fetchall()}

            print(f"ingest.artifact reconciliation ({mode})")
            for rule in VERIFIED_RULES:
                cur.execute(
                    "SELECT count(*) FROM ingest.artifact "
                    "WHERE dataset_id = %s AND status = 'downloaded'",
                    (rule.dataset_id,),
                )
                downloaded_count = int(cur.fetchone()[0])

                schema, table = rule.target_table.split(".", 1)
                cur.execute(
                    """
                    SELECT coalesce(c.reltuples::bigint, 0)
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = %s AND c.relname = %s
                    """,
                    (schema, table),
                )
                row = cur.fetchone()
                target_rows = int(row[0]) if row else 0

                eligible, reason = evaluate_rule(
                    rule,
                    downloaded_count=downloaded_count,
                    target_rows=target_rows,
                    check_statuses=check_statuses,
                )
                status_tag = "ELIGIBLE" if eligible else "SKIP"
                print(
                    f"  [{status_tag}] {rule.dataset_id}: "
                    f"{downloaded_count:,} downloaded — {reason}"
                )
                if eligible:
                    total_eligible += downloaded_count
                    if args.apply:
                        cur.execute(
                            "UPDATE ingest.artifact SET status = 'loaded' "
                            "WHERE dataset_id = %s AND status = 'downloaded'",
                            (rule.dataset_id,),
                        )
                        total_updated += int(cur.rowcount or 0)

        if args.apply:
            conn.commit()
            print(f"Updated {total_updated:,} artifacts to status='loaded'.")
        else:
            conn.rollback()
            print(
                f"Dry run complete: {total_eligible:,} artifacts eligible "
                "(re-run with --apply to update)."
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
