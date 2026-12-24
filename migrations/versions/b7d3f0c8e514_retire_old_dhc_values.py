"""Drop ``fact.decennial_dhc_value``, two 2020 figures that the complete census tables now hold.

The table is dropped only if every one of its figures is found, equal, in the new tables.

Its loader also typed the parts of states and counties (urban, rural, inside a metro area and so on) as whole states and counties in
``core.geography``. They become ``state_part`` and ``county_part``. They are not deleted: that would search every table that points at an area.

Revision ID: b7d3f0c8e514
Revises: a4c9e1f7b382
"""

from __future__ import annotations

from alembic import op

revision = "b7d3f0c8e514"
down_revision = "a4c9e1f7b382"
branch_labels = None
depends_on = None

#: Two digits after the level and its version say which part of the area is meant; 00 is the whole.
PARTS = r"geoid ~ '^(040|050)..(?!00)[0-9A-Z]{2}US'"


def upgrade() -> None:
    """Prove the copy, drop the table, name the parts."""
    op.execute(
        """
        DO $$
        DECLARE missing bigint;
        BEGIN
            SELECT count(*) INTO missing FROM fact.decennial_dhc_value o JOIN core.geography g USING (geography_id)
            WHERE NOT EXISTS (
                SELECT FROM fact.decennial_area a JOIN fact.decennial_value v USING (area_no)
                JOIN fact.decennial_field f ON f.table_key = v.table_key
                WHERE a.census_year = o.release_year AND a.geoid = g.geoid AND f.field_id = o.variable_id
                AND f.table_key / 1000000 = o.release_year AND v.figures[f.position] IS NOT DISTINCT FROM o.value::double precision);
            IF missing > 0 THEN
                RAISE EXCEPTION '% older census figures are not in the complete tables', missing
                    USING HINT = 'Run research-db load-decennial --year 2020 first.';
            END IF;
        END $$
        """
    )
    op.execute("DROP TABLE fact.decennial_dhc_value")
    op.execute(f"UPDATE core.geography SET geography_type = geography_type || '_part' WHERE geography_type IN ('state', 'county') AND {PARTS}")


def downgrade() -> None:
    """Bring back the empty table and the old types."""
    op.execute(f"UPDATE core.geography SET geography_type = replace(geography_type, '_part', '') WHERE geography_type IN ('state_part', 'county_part') AND {PARTS}")
    op.execute(
        """
        CREATE TABLE fact.decennial_dhc_value (
            dhc_value_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            release_year integer NOT NULL,
            geography_id uuid NOT NULL REFERENCES core.geography,
            table_id text NOT NULL,
            variable_id text NOT NULL,
            value bigint,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact,
            source_member text NOT NULL,
            source_ordinal bigint NOT NULL,
            UNIQUE (source_artifact_id, source_member, source_ordinal, variable_id)
        )
        """
    )
    op.execute("CREATE INDEX dhc_value_lookup_idx ON fact.decennial_dhc_value (release_year, geography_id, table_id, variable_id)")
