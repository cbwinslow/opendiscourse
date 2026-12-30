"""The words of each Senate amendment, cut out of the Congressional Record.

Revision ID: d2f7a4c9e518
Revises: b6e1d9a3c852
"""

from __future__ import annotations

from alembic import op

revision = "d2f7a4c9e518"
down_revision = "b6e1d9a3c852"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the table, empty; `research-db load-amendment-words` fills it."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS core.amendment_words ( amendment_congress INTEGER NOT NULL, amendment_type TEXT NOT NULL, amendment_number TEXT
        NOT NULL, entry INTEGER NOT NULL, page_key TEXT NOT NULL, on_linked_page BOOLEAN NOT NULL, layout TEXT, shared_with SMALLINT,
        doubtful BOOLEAN, words TEXT, source_artifact_id UUID, PRIMARY KEY (amendment_congress, amendment_type, amendment_number, entry), CONSTRAINT amendment_words_source CHECK
        ((words IS NULL) = (layout IS NULL) AND (words IS NULL) = (doubtful IS NULL) AND (words IS NULL) = (source_artifact_id IS NULL)), FOREIGN KEY(source_artifact_id) REFERENCES
        ingest.artifact (artifact_id) )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS amendment_words_page_idx ON core.amendment_words (page_key)")


def downgrade() -> None:
    """Remove the table; the issues of the Record it was cut from stay."""
    op.execute("DROP TABLE IF EXISTS core.amendment_words")
