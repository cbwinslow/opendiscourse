"""The U.S. Code: the releases of the Law Revision Counsel and the yearly editions since 1994.

Revision ID: a7d2e9c4b1f6
Revises: e3a9c5f2b714
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op

revision = "a7d2e9c4b1f6"
down_revision = "e3a9c5f2b714"
branch_labels = None
depends_on = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS core.usc_text ( text_id BIGINT GENERATED ALWAYS AS IDENTITY, sha256 BYTEA NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY (text_id), CONSTRAINT usc_text_sha256_key UNIQUE (sha256) )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.usc_text_reference ( text_id BIGINT NOT NULL, entry INTEGER NOT NULL, target TEXT NOT NULL, printed
    TEXT, PRIMARY KEY (text_id, entry), FOREIGN KEY(text_id) REFERENCES core.usc_text (text_id) ON DELETE CASCADE )
    """,
    """
    CREATE INDEX IF NOT EXISTS usc_text_reference_target_idx ON core.usc_text_reference (target text_pattern_ops)
    """,
    """
    CREATE TABLE IF NOT EXISTS core.usc_edition ( edition TEXT NOT NULL, kind TEXT NOT NULL, as_of DATE, congress SMALLINT,
    files_listed SMALLINT NOT NULL, only_pdf TEXT[] NOT NULL, PRIMARY KEY (edition), CONSTRAINT usc_edition_kind_check CHECK (kind IN
    ('annual', 'release')) )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.usc_file ( edition TEXT NOT NULL, file TEXT NOT NULL, current_through DATE, units INTEGER NOT NULL,
    characters INTEGER NOT NULL, characters_kept INTEGER NOT NULL, left_out JSONB NOT NULL, meta JSONB NOT NULL, source_artifact_id UUID
    NOT NULL, loaded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, PRIMARY KEY (edition, file), FOREIGN KEY(edition) REFERENCES
    core.usc_edition (edition) ON DELETE CASCADE, FOREIGN KEY(source_artifact_id) REFERENCES ingest.artifact (artifact_id) )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.usc_unit ( edition TEXT NOT NULL, file TEXT NOT NULL, entry INTEGER NOT NULL, title TEXT NOT NULL,
    kind TEXT NOT NULL, number TEXT, identifier TEXT, heading TEXT, parent INTEGER, status TEXT, text_id BIGINT, credit_id BIGINT,
    PRIMARY KEY (edition, file, entry), FOREIGN KEY(edition, file) REFERENCES core.usc_file (edition, file) ON DELETE CASCADE, FOREIGN
    KEY(text_id) REFERENCES core.usc_text (text_id), FOREIGN KEY(credit_id) REFERENCES core.usc_text (text_id) )
    """,
    """
    CREATE INDEX IF NOT EXISTS usc_unit_credit_idx ON core.usc_unit (credit_id)
    """,
    """
    CREATE INDEX IF NOT EXISTS usc_unit_identifier_idx ON core.usc_unit (identifier, edition)
    """,
    """
    CREATE INDEX IF NOT EXISTS usc_unit_number_idx ON core.usc_unit (title, number, edition)
    """,
    """
    CREATE INDEX IF NOT EXISTS usc_unit_text_idx ON core.usc_unit (text_id)
    """,
    """
    CREATE TABLE IF NOT EXISTS core.usc_note ( edition TEXT NOT NULL, file TEXT NOT NULL, entry INTEGER NOT NULL, note INTEGER NOT NULL,
    topic TEXT, heading TEXT, text_id BIGINT, PRIMARY KEY (edition, file, entry, note), FOREIGN KEY(edition, file, entry) REFERENCES
    core.usc_unit (edition, file, entry) ON DELETE CASCADE, FOREIGN KEY(text_id) REFERENCES core.usc_text (text_id) )
    """,
    """
    CREATE INDEX IF NOT EXISTS usc_note_text_idx ON core.usc_note (text_id)
    """,
    """
    CREATE OR REPLACE VIEW core.us_code_section AS
    SELECT u.title, u.number, u.identifier, u.heading, u.status, b.body, c.body AS credit, u.edition, e.as_of, u.file, u.entry, u.text_id
    FROM core.usc_unit u JOIN core.usc_edition e USING (edition) LEFT JOIN core.usc_text b ON b.text_id = u.text_id LEFT JOIN core.usc_text c ON c.text_id = u.credit_id
    WHERE u.kind = 'section' AND u.edition = (SELECT n.edition FROM core.usc_edition n WHERE n.kind = 'release' AND EXISTS (SELECT 1 FROM core.usc_file f WHERE f.edition = n.edition)
    ORDER BY n.as_of DESC, n.edition DESC LIMIT 1)
    """,
    """
    CREATE OR REPLACE VIEW core.us_code_section_history AS
    SELECT u.title, u.number, u.identifier, u.text_id, min(u.edition) AS first_edition, max(u.edition) AS last_edition, count(DISTINCT u.edition) AS editions,
    (array_agg(u.heading ORDER BY u.edition DESC))[1] AS heading, (array_agg(u.status ORDER BY u.edition DESC))[1] AS status
    FROM core.usc_unit u JOIN core.usc_edition e USING (edition) WHERE u.kind = 'section' AND e.kind = 'annual' GROUP BY u.title, u.number, u.identifier, u.text_id
    """,
)


def upgrade() -> None:
    """Create the tables, empty, and the views of the Code as it stands and of each section's history."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the retained files stay."""
    for view in ("us_code_section_history", "us_code_section"):
        op.execute(f"DROP VIEW IF EXISTS core.{view}")
    for table in ("usc_note", "usc_unit", "usc_file", "usc_edition", "usc_text_reference", "usc_text"):
        op.execute(f"DROP TABLE IF EXISTS core.{table}")
