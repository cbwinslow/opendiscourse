"""Packed ACS table rows (``fact.acs_table_row``) and field-dictionary provenance.

One row per release x geography x table, with estimates and margins of error as
parallel arrays in the catalog's field order (ADR-0006). LIST-partitioned by
``release_year`` from creation; only the 2024 partition exists. Also adds nullable
source evidence columns to ``catalog.dataset_field``.

Revision ID: d4b7e2a9c6f1
Revises: c5a1e7d93b48
"""

from collections.abc import Sequence

from alembic import op

revision: str = "d4b7e2a9c6f1"
down_revision: str | Sequence[str] | None = "c5a1e7d93b48"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the partitioned fact table, its 2024 partition, and a field-level view."""
    op.execute(
        """
        ALTER TABLE catalog.dataset_field
            ADD COLUMN IF NOT EXISTS source_artifact_id uuid REFERENCES ingest.artifact(artifact_id),
            ADD COLUMN IF NOT EXISTS source_ordinal bigint
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.acs_table_row (
            release_year smallint NOT NULL,
            period_start date NOT NULL,
            period_end date NOT NULL,
            survey_window_years smallint NOT NULL,
            geography_id uuid NOT NULL REFERENCES core.geography(geography_id),
            boundary_id uuid REFERENCES core.geography_boundary(boundary_id),
            table_id text NOT NULL,
            field_count smallint NOT NULL,
            field_order_sha256 text NOT NULL,
            estimates double precision[] NOT NULL,
            margins_of_error double precision[] NOT NULL,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            source_ordinal bigint NOT NULL,
            loaded_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (release_year, geography_id, table_id),
            CONSTRAINT acs_table_row_field_count_check CHECK (field_count > 0),
            CONSTRAINT acs_table_row_estimates_len_check CHECK (cardinality(estimates) = field_count),
            CONSTRAINT acs_table_row_moe_len_check CHECK (cardinality(margins_of_error) = field_count),
            CONSTRAINT acs_table_row_period_check CHECK (period_start < period_end)
        ) PARTITION BY LIST (release_year)
        """
    )
    op.execute(
        "CREATE TABLE IF NOT EXISTS fact.acs_table_row_2024 PARTITION OF fact.acs_table_row FOR VALUES IN (2024)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS acs_table_row_geo_idx ON fact.acs_table_row (geography_id, table_id)"
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW fact.acs_table_row_field AS
        WITH ordered AS (
            SELECT valid_from, metadata->>'table_id' AS table_id, field_id,
                   row_number() OVER (
                       PARTITION BY valid_from, metadata->>'table_id' ORDER BY field_id
                   ) AS ordinal
            FROM catalog.dataset_field
            WHERE dataset_id = 'census.acs_5_bulk' AND field_id ~ '^[A-Z0-9]+_E[0-9]+$'
        )
        SELECT r.release_year, r.geography_id, r.boundary_id, r.table_id,
               o.field_id AS estimate_field_id, o.ordinal AS field_ordinal,
               r.estimates[o.ordinal] AS estimate,
               r.margins_of_error[o.ordinal] AS margin_of_error,
               r.source_artifact_id, r.source_ordinal
        FROM fact.acs_table_row r
        JOIN ordered o
          ON o.table_id = r.table_id AND o.valid_from = make_date(r.release_year, 1, 1)
        """
    )


def downgrade() -> None:
    """Drop the view, the partitioned table and the provenance columns."""
    op.execute("DROP VIEW IF EXISTS fact.acs_table_row_field")
    op.execute("DROP TABLE IF EXISTS fact.acs_table_row")
    op.execute(
        "ALTER TABLE catalog.dataset_field DROP COLUMN IF EXISTS source_ordinal, DROP COLUMN IF EXISTS source_artifact_id"
    )
