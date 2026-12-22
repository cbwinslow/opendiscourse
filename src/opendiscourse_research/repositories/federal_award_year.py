"""SQL for federal awards by fiscal year (``fact.federal_award_year``)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import psycopg

_PREFIX = {"contracts": "CONT", "assistance": "ASST"}
_INPUT = (
    "award_key text, award_group text, type_code text, award_id text, recipient_uei text, parent_uei text, recipient_name text, "
    "recipient_county text, recipient_district text, place_state text, place_county text, place_district text, place_country text, "
    "agency_code text, sub_agency_code text, program_code text, product_code text, competition_code text, description text, "
    "obligated numeric(20,2), loan_value numeric(20,2), transactions integer, first_date date, last_date date"
)


def loaded_awards(conn: psycopg.Connection, fiscal_year: int, family: str, artifact_id: str) -> int:
    """Rows already saved from exactly this file; 0 when the year must be loaded."""
    row = conn.execute(
        "SELECT count(*) AS n FROM fact.federal_award_year WHERE fiscal_year = %s AND source_artifact_id = %s AND left(award_key, 4) = %s",
        (fiscal_year, artifact_id, _PREFIX[family]),
    ).fetchone()
    return int(row["n"]) if row else 0


def replace_year(
    conn: psycopg.Connection, fiscal_year: int, family: str, csv_path: Path, agencies: list[tuple[Any, ...]], artifact_id: str,
) -> dict[str, Any]:
    """Replace one year and family with the summed file inside the caller's transaction; returns saved totals."""
    with conn.cursor() as cur:
        cur.execute(f"CREATE TEMP TABLE award_in ({_INPUT}) ON COMMIT DROP")
        with csv_path.open("rb") as source, cur.copy("COPY award_in FROM STDIN (FORMAT csv, NULL '')") as copy:
            while chunk := source.read(1 << 20):
                copy.write(chunk)
        cur.execute("ANALYZE award_in")
        cur.executemany(
            "INSERT INTO fact.federal_award_agency VALUES (%s, %s, %s, %s) ON CONFLICT (agency_code, sub_agency_code) DO UPDATE "
            "SET agency_name = EXCLUDED.agency_name, sub_agency_name = EXCLUDED.sub_agency_name",
            agencies,
        )
        cur.execute(
            """
            CREATE TEMP TABLE new_recipient ON COMMIT DROP AS
            SELECT DISTINCT ON (a.recipient_uei) gen_random_uuid() AS organization_id, a.recipient_uei AS uei,
                   coalesce(a.recipient_name, a.recipient_uei) AS name
            FROM award_in a
            WHERE a.recipient_uei IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM core.organization_identifier i WHERE i.namespace = 'uei' AND i.external_id = a.recipient_uei)
            ORDER BY a.recipient_uei, a.last_date DESC NULLS LAST, a.award_key
            """
        )
        cur.execute(
            "INSERT INTO core.organization (organization_id, organization_type, name, metadata) "
            "SELECT organization_id, 'award_recipient', name, '{\"source\": \"usaspending.awards\"}'::jsonb FROM new_recipient"
        )
        added = cur.rowcount
        cur.execute(
            "INSERT INTO core.organization_identifier (organization_id, namespace, external_id) SELECT organization_id, 'uei', uei FROM new_recipient"
        )
        cur.execute(
            "DELETE FROM fact.federal_award_year WHERE fiscal_year = %s AND left(award_key, 4) = %s", (fiscal_year, _PREFIX[family])
        )
        cur.execute(
            """
            INSERT INTO fact.federal_award_year (
                fiscal_year, award_key, award_group, award_type_code, award_id, recipient_uei, recipient_organization_id, parent_uei,
                recipient_name, recipient_county_geoid, recipient_district_geoid, place_state_fips, place_county_geoid,
                place_district_geoid, place_country_code, agency_code, sub_agency_code, program_code, product_code, competition_code,
                description, obligated_amount, loan_face_value, transaction_count, first_action_date, last_action_date, source_artifact_id)
            SELECT %s, a.award_key, a.award_group, a.type_code, a.award_id, a.recipient_uei, i.organization_id, a.parent_uei,
                   a.recipient_name, a.recipient_county, a.recipient_district, a.place_state, a.place_county, a.place_district,
                   a.place_country, a.agency_code, a.sub_agency_code, a.program_code, a.product_code, a.competition_code,
                   a.description, a.obligated, a.loan_value, a.transactions, a.first_date, a.last_date, %s
            FROM award_in a LEFT JOIN core.organization_identifier i ON i.namespace = 'uei' AND i.external_id = a.recipient_uei
            """,
            (fiscal_year, artifact_id),
        )
        saved = cur.execute(
            "SELECT count(*) AS awards, sum(transaction_count)::bigint AS transactions, sum(obligated_amount) AS obligated, "
            "count(recipient_organization_id) AS linked_to_a_recipient FROM fact.federal_award_year "
            "WHERE fiscal_year = %s AND left(award_key, 4) = %s",
            (fiscal_year, _PREFIX[family]),
        ).fetchone()
    assert saved is not None
    return {**saved, "new_recipients": added}
