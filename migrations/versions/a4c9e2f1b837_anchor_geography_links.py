"""Reusable anchor geography link tables for EPA TRI facilities and ZIP5 codes.

Revision ID: a4c9e2f1b837
Revises: f3c8d1e5b726
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "a4c9e2f1b837"
down_revision: str | Sequence[str] | None = "f3c8d1e5b726"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create indexed facility and ZIP5 geography anchor tables."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.epa_tri_facility_geography (
            trifid text PRIMARY KEY,
            state text,
            county text,
            zip_code text,
            latitude double precision,
            longitude double precision,
            county_geography_id uuid REFERENCES core.geography (geography_id),
            county_geoid text,
            county_vintage integer,
            state_fips text,
            district_geography_id uuid REFERENCES core.geography (geography_id),
            district_geoid text,
            district_vintage integer,
            match_method text NOT NULL CHECK (
                match_method IN ('point_in_polygon', 'missing_coords', 'unmatched')
            ),
            linked_at timestamp with time zone NOT NULL DEFAULT now()
        );

        CREATE INDEX IF NOT EXISTS epa_tri_facility_geo_county_idx
            ON fact.epa_tri_facility_geography (county_geoid)
            WHERE county_geoid IS NOT NULL;
        CREATE INDEX IF NOT EXISTS epa_tri_facility_geo_district_idx
            ON fact.epa_tri_facility_geography (district_geoid)
            WHERE district_geoid IS NOT NULL;
        CREATE INDEX IF NOT EXISTS epa_tri_facility_geo_state_fips_idx
            ON fact.epa_tri_facility_geography (state_fips)
            WHERE state_fips IS NOT NULL;

        CREATE TABLE IF NOT EXISTS fact.zip_geography_anchor (
            zip5 text PRIMARY KEY CHECK (zip5 ~ '^[0-9]{5}$'),
            zcta_geography_id uuid REFERENCES core.geography (geography_id),
            zcta_vintage integer,
            county_geography_id uuid REFERENCES core.geography (geography_id),
            county_geoid text,
            county_vintage integer,
            state_fips text,
            district_geography_id uuid REFERENCES core.geography (geography_id),
            district_geoid text,
            district_vintage integer,
            match_method text NOT NULL CHECK (
                match_method IN ('zcta_centroid_in_polygon', 'unmatched')
            ),
            note text NOT NULL DEFAULT (
                'Approximate centroid assignment; ZIPs/ZCTAs may span multiple counties or districts.'
            ),
            linked_at timestamp with time zone NOT NULL DEFAULT now()
        );

        CREATE INDEX IF NOT EXISTS zip_geography_anchor_county_idx
            ON fact.zip_geography_anchor (county_geoid)
            WHERE county_geoid IS NOT NULL;
        CREATE INDEX IF NOT EXISTS zip_geography_anchor_district_idx
            ON fact.zip_geography_anchor (district_geoid)
            WHERE district_geoid IS NOT NULL;
        CREATE INDEX IF NOT EXISTS zip_geography_anchor_state_fips_idx
            ON fact.zip_geography_anchor (state_fips)
            WHERE state_fips IS NOT NULL;
        """
    )


def downgrade() -> None:
    """Drop reusable anchor geography link tables."""
    op.execute(
        """
        DROP TABLE IF EXISTS fact.zip_geography_anchor;
        DROP TABLE IF EXISTS fact.epa_tri_facility_geography;
        """
    )
