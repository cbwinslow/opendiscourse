"""IRS SOI congressional-district tax statistics (``fact.irs_soi_district_value``).

One row per tax year x state x district code x AGI bracket x published variable. The rows are
tabulated on a stated Congress (118th for tax year 2023) and are deliberately NOT linked to a
``core.geography`` row: the warehouse holds 119th-Congress districts only, so a join would
silently misassign voters in redistricted states.

Revision ID: a7e2c9d4f163
Revises: f1d9b4c27a85
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a7e2c9d4f163"
down_revision: str | Sequence[str] | None = "f1d9b4c27a85"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create fact.irs_soi_district_value."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.irs_soi_district_value (
            tax_year smallint NOT NULL,
            congress smallint NOT NULL,
            state_fips text NOT NULL,
            district_code text NOT NULL,
            row_kind text NOT NULL,
            agi_stub smallint NOT NULL,
            variable text NOT NULL,
            value double precision NOT NULL,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            source_ordinal bigint NOT NULL,
            loaded_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (tax_year, state_fips, district_code, agi_stub, variable),
            CONSTRAINT irs_soi_row_kind_check CHECK (row_kind IN ('national', 'state_total', 'district')),
            CONSTRAINT irs_soi_agi_stub_check CHECK (agi_stub BETWEEN 0 AND 10)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS irs_soi_district_kind_idx ON fact.irs_soi_district_value (tax_year, row_kind, state_fips)")


def downgrade() -> None:
    """Drop fact.irs_soi_district_value."""
    op.execute("DROP TABLE IF EXISTS fact.irs_soi_district_value")
