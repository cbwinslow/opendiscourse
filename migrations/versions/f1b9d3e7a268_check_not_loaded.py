"""Let a data check say that its data is not loaded, apart from passing.

Revision ID: f1b9d3e7a268
Revises: e4a7c2d9b516
"""

from __future__ import annotations

from alembic import op

revision = "f1b9d3e7a268"
down_revision = "e4a7c2d9b516"
branch_labels = None
depends_on = None


def _allow(statuses: str) -> None:
    op.execute(f"ALTER TABLE ingest.data_check DROP CONSTRAINT IF EXISTS data_check_status_check, ADD CONSTRAINT data_check_status_check CHECK (status IN ({statuses}))")


def upgrade() -> None:
    """Add the status ``not_loaded``."""
    _allow("'pass', 'fail', 'could_not_run', 'not_loaded'")


def downgrade() -> None:
    """Return to three statuses; results that prove nothing are removed, not turned into passes."""
    op.execute("DELETE FROM ingest.data_check WHERE status = 'not_loaded'")
    _allow("'pass', 'fail', 'could_not_run'")
