"""Add vote_kind and vote_kind_version columns to core.roll_call (R3).

Classifies every roll call into a versioned canonical category (passage,
amendment, procedural, nomination, treaty, election, other) so downstream
profiles never confuse a procedural or amendment vote with final passage.

Revision ID: f1b7d3e9a204
Revises: e5a3f9c1b846
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f1b7d3e9a204"
down_revision: str | Sequence[str] | None = "e5a3f9c1b846"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ALLOWED = "'passage', 'amendment', 'procedural', 'nomination', 'treaty', 'election', 'other'"


def upgrade() -> None:
    """Add vote_kind and vote_kind_version (idempotently for bootstrap adoption)."""
    op.execute("ALTER TABLE core.roll_call ADD COLUMN IF NOT EXISTS vote_kind TEXT")
    op.execute("ALTER TABLE core.roll_call ADD COLUMN IF NOT EXISTS vote_kind_version TEXT")
    op.execute(
        f"""
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'roll_call_vote_kind_check'
                  AND conrelid = 'core.roll_call'::regclass
            ) THEN
                ALTER TABLE core.roll_call
                    ADD CONSTRAINT roll_call_vote_kind_check
                    CHECK (vote_kind IS NULL OR vote_kind IN ({_ALLOWED}));
            END IF;
        END $$
        """
    )


def downgrade() -> None:
    """Drop vote_kind check constraint and columns."""
    op.execute("ALTER TABLE core.roll_call DROP CONSTRAINT IF EXISTS roll_call_vote_kind_check")
    op.execute("ALTER TABLE core.roll_call DROP COLUMN IF EXISTS vote_kind_version")
    op.execute("ALTER TABLE core.roll_call DROP COLUMN IF EXISTS vote_kind")
