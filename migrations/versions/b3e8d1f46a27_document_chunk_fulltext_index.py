"""Full-text search index over core.document_chunk.text (Phase 8B follow-up).

After the full bill-text backfill, ``core.document_chunk`` holds ~943k clause
chunks. A GIN index on ``to_tsvector('english', text)`` lets ``websearch_to_tsquery``
searches over ``mart.mart_bill_clauses.clause_text`` avoid a sequential scan.
Queries must use the same expression: ``to_tsvector('english', text)``.
Schema only: no rows change.

Revision ID: b3e8d1f46a27
Revises: a9c4e2b81f30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b3e8d1f46a27"
down_revision: str | Sequence[str] | None = "a9c4e2b81f30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the GIN full-text index on core.document_chunk.text if absent."""
    op.execute(
        "CREATE INDEX IF NOT EXISTS document_chunk_text_fts_idx "
        "ON core.document_chunk USING gin (to_tsvector('english', text))"
    )


def downgrade() -> None:
    """Drop the full-text index."""
    op.execute("DROP INDEX IF EXISTS core.document_chunk_text_fts_idx")
