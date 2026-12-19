"""LODES jobs by congressional district (``fact.lodes_district_measure``, ``fact.lodes_district_flow``).

LEHD Origin-Destination Employment Statistics block-level jobs, aggregated to the 119th-Congress
district the LEHD crosswalk assigns each 2020 census block to. Measures are workplace-side (WAC)
or residence-side (RAC) job counts; flows are home-district to work-district commute pairs (OD).

Revision ID: b8f4d2a6c935
Revises: a7e2c9d4f163
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b8f4d2a6c935"
down_revision: str | Sequence[str] | None = "a7e2c9d4f163"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the two LODES district tables."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.lodes_district_measure (
            lodes_year smallint NOT NULL,
            geography_id uuid NOT NULL REFERENCES core.geography(geography_id),
            boundary_id uuid REFERENCES core.geography_boundary(boundary_id),
            side text NOT NULL,
            measure text NOT NULL,
            jobs bigint NOT NULL,
            blocks integer NOT NULL,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            loaded_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (lodes_year, geography_id, side, measure),
            CONSTRAINT lodes_measure_side_check CHECK (side IN ('workplace', 'residence'))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.lodes_district_flow (
            lodes_year smallint NOT NULL,
            home_geography_id uuid NOT NULL REFERENCES core.geography(geography_id),
            work_geography_id uuid NOT NULL REFERENCES core.geography(geography_id),
            measure text NOT NULL,
            jobs bigint NOT NULL,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            loaded_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (lodes_year, home_geography_id, work_geography_id, measure)
        )
        """
    )


def downgrade() -> None:
    """Drop the LODES district tables."""
    op.execute("DROP TABLE IF EXISTS fact.lodes_district_flow")
    op.execute("DROP TABLE IF EXISTS fact.lodes_district_measure")
