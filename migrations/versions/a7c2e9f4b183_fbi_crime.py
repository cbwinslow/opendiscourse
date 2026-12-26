"""FBI Crime Data Explorer agencies and monthly state crime series (1985-present).

Revision ID: a7c2e9f4b183
Revises: c7e4b2d9a513
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "a7c2e9f4b183"
down_revision: str | Sequence[str] | None = "c7e4b2d9a513"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create typed tables for FBI CDE law-enforcement agencies and monthly crime data."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.fbi_crime_agency (
            ori text PRIMARY KEY,
            state_abbr text NOT NULL,
            state_name text,
            agency_name text,
            agency_type_name text,
            counties text,
            is_nibrs boolean,
            nibrs_start_date text,
            latitude double precision,
            longitude double precision,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact (artifact_id),
            source_run_id uuid NOT NULL REFERENCES ingest.run (run_id),
            raw_record jsonb NOT NULL
        );

        CREATE INDEX IF NOT EXISTS fbi_crime_agency_state_idx
            ON fact.fbi_crime_agency (state_abbr);

        CREATE TABLE IF NOT EXISTS fact.fbi_crime_series_file (
            state_abbr text NOT NULL,
            offense text NOT NULL,
            from_month text NOT NULL,
            to_month text NOT NULL,
            max_data_date text,
            last_refresh_date text,
            row_count integer NOT NULL DEFAULT 0,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact (artifact_id),
            source_run_id uuid NOT NULL REFERENCES ingest.run (run_id),
            PRIMARY KEY (state_abbr, offense)
        );

        CREATE TABLE IF NOT EXISTS fact.fbi_crime_monthly (
            state_abbr text NOT NULL,
            offense text NOT NULL,
            period_month date NOT NULL,
            offense_rate numeric(12,4),
            clearance_rate numeric(12,4),
            offense_count integer,
            clearance_count integer,
            population bigint,
            participated_population bigint,
            coverage_pct numeric(7,4),
            PRIMARY KEY (state_abbr, offense, period_month),
            FOREIGN KEY (state_abbr, offense)
                REFERENCES fact.fbi_crime_series_file (state_abbr, offense) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS fbi_crime_monthly_period_idx
            ON fact.fbi_crime_monthly (period_month, offense);

        COMMENT ON TABLE fact.fbi_crime_agency IS
            'U.S. law-enforcement agencies from FBI Crime Data Explorer (agency/byStateAbbr), preserving full source JSON in raw_record.';
        COMMENT ON TABLE fact.fbi_crime_series_file IS
            'Provenance metadata for each downloaded state x offense summarized crime JSON response.';
        COMMENT ON TABLE fact.fbi_crime_monthly IS
            'Monthly state-level crime rates, clearances, counts, population, and reporting coverage from FBI CDE (UCR/NIBRS).';
        """
    )


def downgrade() -> None:
    """Drop FBI crime tables; retained JSON evidence stays in DATA_ROOT."""
    op.execute(
        "DROP TABLE IF EXISTS fact.fbi_crime_monthly; "
        "DROP TABLE IF EXISTS fact.fbi_crime_series_file; "
        "DROP TABLE IF EXISTS fact.fbi_crime_agency;"
    )
