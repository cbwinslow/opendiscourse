"""Citizen voting-age population estimates (``fact.cvap_estimate``).

Census CVAP special tabulation from the 5-year ACS: one row per release x district x
race/ethnicity line, with total, voting-age, citizen and citizen-voting-age estimates and
their margins of error. District rows point at the exact boundary vintage they were
tabulated on.

Revision ID: e6c3a8d1b472
Revises: d4b7e2a9c6f1
"""

from collections.abc import Sequence

from alembic import op

revision: str = "e6c3a8d1b472"
down_revision: str | Sequence[str] | None = "d4b7e2a9c6f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create fact.cvap_estimate."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.cvap_estimate (
            release_year smallint NOT NULL,
            period_start date NOT NULL,
            period_end date NOT NULL,
            geography_id uuid NOT NULL REFERENCES core.geography(geography_id),
            boundary_id uuid REFERENCES core.geography_boundary(boundary_id),
            line_number smallint NOT NULL,
            line_title text NOT NULL,
            total_estimate double precision,
            total_moe double precision,
            voting_age_estimate double precision,
            voting_age_moe double precision,
            citizen_estimate double precision,
            citizen_moe double precision,
            cvap_estimate double precision,
            cvap_moe double precision,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            source_member text NOT NULL,
            source_ordinal bigint NOT NULL,
            loaded_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (release_year, geography_id, line_number),
            CONSTRAINT cvap_estimate_line_check CHECK (line_number BETWEEN 1 AND 13),
            CONSTRAINT cvap_estimate_period_check CHECK (period_start < period_end)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS cvap_estimate_boundary_idx ON fact.cvap_estimate (boundary_id)")


def downgrade() -> None:
    """Drop fact.cvap_estimate."""
    op.execute("DROP TABLE IF EXISTS fact.cvap_estimate")
