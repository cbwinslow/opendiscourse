"""Add vote_kind and vote_kind_version columns to core.roll_call (R3).

Classifies every roll call into a versioned canonical category (passage,
amendment, procedural, nomination, treaty, election, other) so downstream
profiles never confuse a procedural or amendment vote with final passage.

Revision ID: f1b7d3e9a204
Revises: e5a3f9c1b846
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f1b7d3e9a204"
down_revision: str | Sequence[str] | None = "e5a3f9c1b846"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ALLOWED = "'passage', 'amendment', 'procedural', 'nomination', 'treaty', 'election', 'other'"


def upgrade() -> None:
    """Add vote_kind and vote_kind_version with an allowed-value check."""
    op.add_column("roll_call", sa.Column("vote_kind", sa.Text(), nullable=True), schema="core")
    op.add_column("roll_call", sa.Column("vote_kind_version", sa.Text(), nullable=True), schema="core")
    op.create_check_constraint(
        "roll_call_vote_kind_check",
        "roll_call",
        f"vote_kind IS NULL OR vote_kind IN ({_ALLOWED})",
        schema="core",
    )


def downgrade() -> None:
    """Drop vote_kind check constraint and columns."""
    op.drop_constraint("roll_call_vote_kind_check", "roll_call", schema="core", type_="check")
    op.drop_column("roll_call", "vote_kind_version", schema="core")
    op.drop_column("roll_call", "vote_kind", schema="core")
