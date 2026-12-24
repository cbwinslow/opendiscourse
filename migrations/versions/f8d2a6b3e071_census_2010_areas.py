"""Room for the 2010 census in ``fact.decennial_area``: fourteen columns only its area list has.

Revision ID: f8d2a6b3e071
Revises: e2b7f4a9c156
"""

from __future__ import annotations

from alembic import op

revision = "f8d2a6b3e071"
down_revision = "e2b7f4a9c156"
branch_labels = None
depends_on = None

COLUMNS = ("countysc", "cousubsc", "placesc", "concitsc", "aitsce", "cbsasc", "nectasc", "aianhhsc", "csasc", "cnectasc", "cd111", "sldu10", "sldl10", "uasc")


def upgrade() -> None:
    """Add the columns."""
    for name in COLUMNS:
        op.execute(f"ALTER TABLE fact.decennial_area ADD COLUMN IF NOT EXISTS {name} text")


def downgrade() -> None:
    """Drop the columns; the 2010 census can be loaded again from the retained files."""
    for name in COLUMNS:
        op.execute(f"ALTER TABLE fact.decennial_area DROP COLUMN IF EXISTS {name}")
