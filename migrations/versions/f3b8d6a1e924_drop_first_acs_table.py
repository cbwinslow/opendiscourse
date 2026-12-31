"""Remove the first table of ACS figures, which the area tables replace.

It held the 5-year figures of 2021-2024 for states and counties, one row per number (105 GB), and stored the figures of
parts of a state (urban, rural, ...) under the code of the whole state. ``fact.acs_area_value`` holds every one of its values.

Revision ID: f3b8d6a1e924
Revises: d2f7a4c9e518
"""

from __future__ import annotations

from alembic import op

revision = "f3b8d6a1e924"
down_revision = "d2f7a4c9e518"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Drop the table; refuse while it holds a table of a release that the area tables lack."""
    # Reads the table names by index, one at a time: the live table has 281 million rows.
    op.execute(
        """
        DO $$
        DECLARE lacking text;
        BEGIN
          IF to_regclass('fact.acs_bulk_estimate') IS NULL THEN RETURN; END IF;
          WITH RECURSIVE files AS (
            (SELECT source_artifact_id AS id FROM fact.acs_bulk_estimate ORDER BY 1 LIMIT 1)
            UNION ALL
            SELECT (SELECT e.source_artifact_id FROM fact.acs_bulk_estimate e WHERE e.source_artifact_id > files.id ORDER BY 1 LIMIT 1) FROM files WHERE files.id IS NOT NULL
          )
          SELECT string_agg(DISTINCT held.release_year || ' ' || held.table_id, ', ') INTO lacking
          FROM files CROSS JOIN LATERAL (SELECT e.release_year, e.table_id FROM fact.acs_bulk_estimate e WHERE e.source_artifact_id = files.id LIMIT 1) held
          WHERE NOT EXISTS (SELECT 1 FROM fact.acs_area_table t WHERE t.release_year = held.release_year AND t.table_id = held.table_id AND t.window_years = 5);
          IF lacking IS NOT NULL THEN
            RAISE EXCEPTION 'fact.acs_bulk_estimate holds ACS tables that the area tables lack: %. Load them first with the code from before this change, which does not ask for it: `git checkout b9c51cf6`, `research-db load-area-tables` for these releases, then return and upgrade.', left(lacking, 500);
          END IF;
        END $$
        """
    )
    op.execute("DROP TABLE IF EXISTS fact.acs_bulk_estimate")


def downgrade() -> None:
    """Create the table again, empty: the area tables and the retained files hold the figures."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.acs_bulk_estimate (
          acs_bulk_estimate_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          release_year integer NOT NULL,
          geography_id uuid NOT NULL REFERENCES core.geography(geography_id),
          table_id text NOT NULL,
          field_id text NOT NULL,
          measure text NOT NULL CONSTRAINT acs_bulk_estimate_measure_check CHECK (measure IN ('estimate', 'margin_of_error')),
          value numeric,
          source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
          source_ordinal bigint NOT NULL,
          UNIQUE (source_artifact_id, source_ordinal, field_id)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS acs_bulk_estimate_lookup_idx ON fact.acs_bulk_estimate (release_year, geography_id, table_id, field_id)")
