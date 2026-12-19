"""USAspending award totals by congressional district (``fact.award_district_total``).

Publisher-aggregated district totals from the USAspending ``spending_by_geography`` endpoint
(place of performance, district layer, award level). Obligations and outlays are separate
columns that are never summed together. Each row is a dated snapshot because USAspending data
changes daily; a later snapshot adds rows and never overwrites an earlier one.

Revision ID: c9a5e3b7d146
Revises: b8f4d2a6c935
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c9a5e3b7d146"
down_revision: str | Sequence[str] | None = "b8f4d2a6c935"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create fact.award_district_total."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.award_district_total (
            fiscal_year smallint NOT NULL,
            award_group text NOT NULL,
            snapshot_date date NOT NULL,
            geography_id uuid NOT NULL REFERENCES core.geography(geography_id),
            boundary_id uuid REFERENCES core.geography_boundary(boundary_id),
            scope text NOT NULL,
            spending_level text NOT NULL,
            obligated_amount numeric(20, 2) NOT NULL,
            outlay_amount numeric(20, 2),
            district_basis text NOT NULL,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            loaded_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (fiscal_year, award_group, snapshot_date, geography_id, scope),
            CONSTRAINT award_district_scope_check CHECK (scope IN ('place_of_performance', 'recipient_location')),
            CONSTRAINT award_district_basis_check CHECK (district_basis = 'publisher_direct')
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS award_district_boundary_idx ON fact.award_district_total (boundary_id)")


def downgrade() -> None:
    """Drop fact.award_district_total."""
    op.execute("DROP TABLE IF EXISTS fact.award_district_total")
