"""County Business Patterns congressional-district estimates (``fact.cbp_district_estimate``).

Census publishes one workbook per reference year with establishments, employment and payroll
by 2-digit NAICS sector for each congressional district, with noise flags (G, H, J).

Revision ID: f1d9b4c27a85
Revises: e6c3a8d1b472
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f1d9b4c27a85"
down_revision: str | Sequence[str] | None = "e6c3a8d1b472"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create fact.cbp_district_estimate."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.cbp_district_estimate (
            reference_year smallint NOT NULL,
            congress smallint NOT NULL,
            geography_id uuid NOT NULL REFERENCES core.geography(geography_id),
            boundary_id uuid REFERENCES core.geography_boundary(boundary_id),
            naics_code text NOT NULL,
            naics_vintage smallint NOT NULL,
            naics_description text NOT NULL,
            establishments integer NOT NULL,
            employment integer NOT NULL,
            employment_noise_flag text NOT NULL,
            q1_payroll_thousands bigint NOT NULL,
            q1_payroll_noise_flag text NOT NULL,
            annual_payroll_thousands bigint NOT NULL,
            annual_payroll_noise_flag text NOT NULL,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            source_ordinal bigint NOT NULL,
            loaded_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (reference_year, geography_id, naics_code),
            CONSTRAINT cbp_district_noise_check CHECK (
                employment_noise_flag IN ('G','H','J') AND q1_payroll_noise_flag IN ('G','H','J')
                AND annual_payroll_noise_flag IN ('G','H','J')
            )
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS cbp_district_boundary_idx ON fact.cbp_district_estimate (boundary_id)")


def downgrade() -> None:
    """Drop fact.cbp_district_estimate."""
    op.execute("DROP TABLE IF EXISTS fact.cbp_district_estimate")
