"""CDC NCHS leading causes of death, weekly deaths by cause, and tract life expectancy.

Revision ID: c9e4a2b7d153
Revises: b8d3f1a6c294
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "c9e4a2b7d153"
down_revision: str | Sequence[str] | None = "b8d3f1a6c294"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create typed tables for CDC NCHS mortality and census-tract life expectancy."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.cdc_mortality_release (
            dataset_key text PRIMARY KEY,
            socrata_id text NOT NULL,
            source_url text NOT NULL,
            row_count integer NOT NULL DEFAULT 0,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact (artifact_id),
            source_run_id uuid NOT NULL REFERENCES ingest.run (run_id)
        );

        CREATE TABLE IF NOT EXISTS fact.cdc_leading_cause_death (
            dataset_key text NOT NULL REFERENCES fact.cdc_mortality_release (dataset_key) ON DELETE CASCADE,
            row_number integer NOT NULL,
            year smallint,
            icd113_cause_name text,
            cause_name text,
            state_name text,
            deaths integer,
            age_adjusted_rate numeric(10,2),
            PRIMARY KEY (dataset_key, row_number)
        );
        CREATE INDEX IF NOT EXISTS cdc_leading_cause_state_year_idx
            ON fact.cdc_leading_cause_death (state_name, year);

        CREATE TABLE IF NOT EXISTS fact.cdc_weekly_death (
            dataset_key text NOT NULL REFERENCES fact.cdc_mortality_release (dataset_key) ON DELETE CASCADE,
            row_number integer NOT NULL,
            jurisdiction text,
            week_ending_date date,
            state_abbreviation text,
            mmwr_year smallint,
            mmwr_week smallint,
            cause_group text,
            number_of_deaths integer,
            cause_subgroup text,
            time_period text,
            suppress text,
            note text,
            average_number_of_deaths numeric(12,2),
            diff_2015_2019_to_2020 numeric(12,2),
            pct_diff_2015_2019_to_2020 numeric(10,2),
            estimate_type text,
            PRIMARY KEY (dataset_key, row_number)
        );
        CREATE INDEX IF NOT EXISTS cdc_weekly_death_state_date_idx
            ON fact.cdc_weekly_death (state_abbreviation, week_ending_date);

        CREATE TABLE IF NOT EXISTS fact.cdc_life_expectancy_tract (
            dataset_key text NOT NULL REFERENCES fact.cdc_mortality_release (dataset_key) ON DELETE CASCADE,
            row_number integer NOT NULL,
            state_name text,
            county_name text,
            tract_geoid text,
            life_expectancy numeric(6,2),
            life_expectancy_range text,
            standard_error numeric(8,4),
            PRIMARY KEY (dataset_key, row_number)
        );
        CREATE INDEX IF NOT EXISTS cdc_life_expectancy_tract_geoid_idx
            ON fact.cdc_life_expectancy_tract (tract_geoid)
            WHERE tract_geoid IS NOT NULL;

        COMMENT ON TABLE fact.cdc_mortality_release IS
            'Provenance metadata for CDC NCHS mortality and life-expectancy CSV exports on data.cdc.gov.';
        COMMENT ON TABLE fact.cdc_leading_cause_death IS
            'NCHS Leading Causes of Death by state and year (data.cdc.gov bi63-dtpu).';
        COMMENT ON TABLE fact.cdc_weekly_death IS
            'NCHS Weekly Counts of Death by jurisdiction and select causes (data.cdc.gov u6jv-9ijr).';
        COMMENT ON TABLE fact.cdc_life_expectancy_tract IS
            'U.S. Life Expectancy at Birth by state and census tract, 2010-2015 (data.cdc.gov 5h56-n989).';
        """
    )


def downgrade() -> None:
    """Drop CDC mortality tables; retained CSV evidence stays in DATA_ROOT."""
    op.execute(
        "DROP TABLE IF EXISTS fact.cdc_life_expectancy_tract; "
        "DROP TABLE IF EXISTS fact.cdc_weekly_death; "
        "DROP TABLE IF EXISTS fact.cdc_leading_cause_death; "
        "DROP TABLE IF EXISTS fact.cdc_mortality_release;"
    )
