"""CDC PLACES local health outcomes (county, place, census tract, ZCTA).

Revision ID: e5c9a3b7d142
Revises: c7e4b2d9a513
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "e5c9a3b7d142"
down_revision: str | Sequence[str] | None = "c7e4b2d9a513"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create normalized, typed tables for CDC PLACES bulk CSV releases."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.cdc_places_release (
            release_year smallint NOT NULL,
            geography_level text NOT NULL CHECK (geography_level IN ('county', 'place', 'tract', 'zcta')),
            socrata_id text NOT NULL,
            source_url text NOT NULL,
            row_count integer NOT NULL DEFAULT 0,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact (artifact_id),
            source_run_id uuid NOT NULL REFERENCES ingest.run (run_id),
            PRIMARY KEY (release_year, geography_level)
        );

        CREATE TABLE IF NOT EXISTS fact.cdc_places_measure (
            measure_id text NOT NULL,
            data_value_type_id text NOT NULL,
            category_id text NOT NULL,
            category text NOT NULL,
            measure text NOT NULL,
            data_value_unit text,
            data_value_type text NOT NULL,
            short_question_text text,
            datasource text,
            PRIMARY KEY (measure_id, data_value_type_id)
        );

        CREATE TABLE IF NOT EXISTS fact.cdc_places_estimate (
            release_year smallint NOT NULL,
            geography_level text NOT NULL CHECK (geography_level IN ('county', 'place', 'tract', 'zcta')),
            location_id text NOT NULL,
            measure_id text NOT NULL,
            data_value_type_id text NOT NULL,
            data_year smallint,
            state_abbr text,
            state_desc text,
            county_name text,
            county_fips text,
            location_name text,
            data_value numeric(7,2),
            low_confidence_limit numeric(7,2),
            high_confidence_limit numeric(7,2),
            total_population integer,
            total_pop_18_plus integer,
            footnote_symbol text,
            footnote text,
            geolocation text,
            PRIMARY KEY (release_year, geography_level, location_id, measure_id, data_value_type_id),
            FOREIGN KEY (release_year, geography_level)
                REFERENCES fact.cdc_places_release (release_year, geography_level) ON DELETE CASCADE,
            FOREIGN KEY (measure_id, data_value_type_id)
                REFERENCES fact.cdc_places_measure (measure_id, data_value_type_id)
        );

        CREATE INDEX IF NOT EXISTS cdc_places_estimate_loc_idx
            ON fact.cdc_places_estimate (geography_level, location_id, release_year);
        CREATE INDEX IF NOT EXISTS cdc_places_estimate_county_idx
            ON fact.cdc_places_estimate (county_fips, release_year)
            WHERE county_fips IS NOT NULL;

        COMMENT ON TABLE fact.cdc_places_release IS
            'One downloaded CDC PLACES bulk CSV release per year and geography level (county, place, tract, zcta).';
        COMMENT ON TABLE fact.cdc_places_measure IS
            'Deduplicated CDC PLACES measure dictionary keyed by (measure_id, data_value_type_id).';
        COMMENT ON TABLE fact.cdc_places_estimate IS
            'CDC PLACES local health outcome estimates across every U.S. county, place, census tract, and ZCTA; location_id holds official FIPS/GEOID/ZCTA codes.';
        """
    )


def downgrade() -> None:
    """Drop CDC PLACES tables; retained CSV evidence stays in DATA_ROOT."""
    op.execute(
        "DROP TABLE IF EXISTS fact.cdc_places_estimate; "
        "DROP TABLE IF EXISTS fact.cdc_places_measure; "
        "DROP TABLE IF EXISTS fact.cdc_places_release;"
    )
