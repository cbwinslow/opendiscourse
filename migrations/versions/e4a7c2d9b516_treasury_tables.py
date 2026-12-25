"""A schema for the Treasury's Fiscal Data: one typed table for each of its 186 published tables, and two lists that explain them.

Revision ID: e4a7c2d9b516
Revises: c9d1f4a7e325
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "e4a7c2d9b516"
down_revision = "c9d1f4a7e325"
branch_labels = None
depends_on = None

#: Fixed statements, so this revision stays the same when the saved catalogue changes. A changed catalogue needs a revision of its own.
STATEMENTS = Path(__file__).resolve().parents[1] / "treasury" / "e4a7c2d9b516.sql"


def upgrade() -> None:
    """Create the schema, its tables and their explanations."""
    op.execute("CREATE SCHEMA IF NOT EXISTS treasury")
    for statement in STATEMENTS.read_text(encoding="utf-8").split(";\n\n"):
        op.execute(statement.replace(":", r"\:"))  # a colon would start a parameter


def downgrade() -> None:
    """Remove the schema; the kept files stay."""
    op.execute("DROP SCHEMA IF EXISTS treasury CASCADE")
