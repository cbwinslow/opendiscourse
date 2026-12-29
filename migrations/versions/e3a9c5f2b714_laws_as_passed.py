"""Laws as passed: the Statutes at Large since 1789 and the laws of recent Congresses.

Revision ID: e3a9c5f2b714
Revises: c1f7a4d8e206
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op

revision = "e3a9c5f2b714"
down_revision = "c1f7a4d8e206"
branch_labels = None
depends_on = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS core.law_file ( file TEXT NOT NULL, volume SMALLINT, congress SMALLINT, documents INTEGER NOT NULL,
    characters INTEGER NOT NULL, characters_kept INTEGER NOT NULL, left_out JSONB NOT NULL, source_artifact_id UUID NOT NULL, loaded_at
    TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, PRIMARY KEY (file), FOREIGN KEY(source_artifact_id) REFERENCES ingest.artifact
    (artifact_id) )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.law_document ( file TEXT NOT NULL, document INTEGER NOT NULL, member TEXT, kind TEXT NOT NULL, law_type
    TEXT, law_number TEXT, printed_number TEXT, congress SMALLINT, session TEXT, title TEXT, citation TEXT, page TEXT, document_date DATE,
    date_printed TEXT, meta JSONB NOT NULL, PRIMARY KEY (file, document), FOREIGN KEY(file) REFERENCES core.law_file (file) ON DELETE
    CASCADE )
    """,
    """
    CREATE INDEX IF NOT EXISTS law_document_citation_idx ON core.law_document (citation)
    """,
    """
    CREATE INDEX IF NOT EXISTS law_document_date_idx ON core.law_document (document_date)
    """,
    """
    CREATE INDEX IF NOT EXISTS law_document_number_idx ON core.law_document (law_number, law_type)
    """,
    """
    CREATE TABLE IF NOT EXISTS core.law_piece ( file TEXT NOT NULL, document INTEGER NOT NULL, piece INTEGER NOT NULL, kind TEXT NOT NULL,
    number TEXT, heading TEXT, page TEXT, body TEXT, margin_notes TEXT, PRIMARY KEY (file, document, piece), FOREIGN KEY(file, document)
    REFERENCES core.law_document (file, document) ON DELETE CASCADE )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.law_reference ( file TEXT NOT NULL, document INTEGER NOT NULL, piece INTEGER NOT NULL, entry INTEGER NOT
    NULL, target TEXT, printed TEXT, in_margin BOOLEAN NOT NULL, PRIMARY KEY (file, document, piece, entry), FOREIGN KEY(file, document,
    piece) REFERENCES core.law_piece (file, document, piece) ON DELETE CASCADE )
    """,
    """
    CREATE INDEX IF NOT EXISTS law_reference_target_idx ON core.law_reference (target text_pattern_ops)
    """,
    """
    CREATE OR REPLACE VIEW core.public_law AS
    SELECT DISTINCT ON (d.law_type, d.law_number) d.law_type, d.law_number, d.congress, d.title, d.citation, d.document_date, d.file, d.document
    FROM core.law_document d JOIN core.law_file f USING (file) WHERE d.law_number IS NOT NULL
    ORDER BY d.law_type, d.law_number, f.volume NULLS LAST, d.file, d.document
    """,
)


def upgrade() -> None:
    """Create the tables, empty, and the view with each numbered law once."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the retained files stay."""
    op.execute("DROP VIEW IF EXISTS core.public_law")
    for table in ("law_reference", "law_piece", "law_document", "law_file"):
        op.execute(f"DROP TABLE IF EXISTS core.{table}")
