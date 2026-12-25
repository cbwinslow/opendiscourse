"""Record the second archive of a Census area release: five-year releases before 2021 keep tracts and block groups apart.

Revision ID: c9d1f4a7e325
Revises: a9c3e6f1d742
"""

from __future__ import annotations

from alembic import op

revision = "c9d1f4a7e325"
down_revision = "a9c3e6f1d742"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add the reference."""
    op.execute("ALTER TABLE fact.acs_area_table ADD COLUMN IF NOT EXISTS second_artifact_id uuid REFERENCES ingest.artifact (artifact_id)")
    op.execute("COMMENT ON COLUMN fact.acs_area_table.second_artifact_id IS 'The archive with tracts and block groups, in five-year releases before 2021'")


def downgrade() -> None:
    """Drop the reference; the tables stay, but a rerun loads those releases again."""
    op.execute("ALTER TABLE fact.acs_area_table DROP COLUMN IF EXISTS second_artifact_id")
