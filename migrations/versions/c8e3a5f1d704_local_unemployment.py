"""Unemployment by month for states, counties, cities and metro areas, from the Bureau of Labor Statistics.

Revision ID: c8e3a5f1d704
Revises: b6d1f8a3c927
"""

from __future__ import annotations

from alembic import op

revision = "c8e3a5f1d704"
down_revision = "b6d1f8a3c927"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the areas, their monthly figures, and the record of what was loaded."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.local_unemployment_area (
            area_code text PRIMARY KEY,
            kind text NOT NULL CONSTRAINT local_unemployment_area_kind_check CHECK (kind IN ('state', 'division', 'county', 'metro', 'city')),
            geoid text, name text, published boolean NOT NULL, checked_at timestamptz NOT NULL DEFAULT now(),
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id)
        );
        CREATE INDEX IF NOT EXISTS local_unemployment_area_geoid_idx ON fact.local_unemployment_area (geoid, kind);
        CREATE TABLE IF NOT EXISTS fact.local_unemployment (
            area_code text NOT NULL REFERENCES fact.local_unemployment_area(area_code), seasonally_adjusted boolean NOT NULL,
            year smallint NOT NULL, month smallint NOT NULL CONSTRAINT local_unemployment_month_check CHECK (month BETWEEN 1 AND 13),
            unemployment_rate numeric, unemployed bigint, employed bigint, labor_force bigint, employment_ratio numeric,
            participation_rate numeric, population bigint, notes text[],
            PRIMARY KEY (area_code, seasonally_adjusted, year, month)
        );
        CREATE INDEX IF NOT EXISTS local_unemployment_period_idx ON fact.local_unemployment (year, month);
        CREATE TABLE IF NOT EXISTS fact.local_unemployment_window (
            area_code text NOT NULL REFERENCES fact.local_unemployment_area(area_code), seasonally_adjusted boolean NOT NULL,
            first_year smallint NOT NULL, row_count integer NOT NULL, loaded_at timestamptz NOT NULL DEFAULT now(),
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            PRIMARY KEY (area_code, seasonally_adjusted, first_year)
        );
        COMMENT ON TABLE fact.local_unemployment IS 'Local Area Unemployment Statistics (BLS): one area in one month; month 13 is the average of the year.';
        COMMENT ON COLUMN fact.local_unemployment.notes IS 'Codes BLS prints beside a figure: P preliminary, N not available. A figure without a number is NULL.';
        """
    )


def downgrade() -> None:
    """Remove the three tables; the kept answers of BLS stay."""
    op.execute("DROP TABLE IF EXISTS fact.local_unemployment_window, fact.local_unemployment, fact.local_unemployment_area")
