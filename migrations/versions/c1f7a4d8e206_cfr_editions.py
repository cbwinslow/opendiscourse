"""The yearly editions of the Code of Federal Regulations, each distinct text stored once.

Revision ID: c1f7a4d8e206
Revises: b8d3f6a1c597
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op

revision = "c1f7a4d8e206"
down_revision = "b8d3f6a1c597"
branch_labels = None
depends_on = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS core.cfr_text ( text_id BIGINT GENERATED ALWAYS AS IDENTITY, sha256 BYTEA NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY (text_id), CONSTRAINT cfr_text_sha256_key UNIQUE (sha256) )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.cfr_volume ( edition SMALLINT NOT NULL, cfr_title SMALLINT NOT NULL, volume SMALLINT NOT NULL, revised
    TEXT, amended TEXT, units INTEGER NOT NULL, characters INTEGER NOT NULL, characters_kept INTEGER NOT NULL, left_out JSONB NOT NULL,
    source_artifact_id UUID NOT NULL, loaded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, PRIMARY KEY (edition, cfr_title, volume),
    FOREIGN KEY(source_artifact_id) REFERENCES ingest.artifact (artifact_id) )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.cfr_unit ( edition SMALLINT NOT NULL, cfr_title SMALLINT NOT NULL, volume SMALLINT NOT NULL, entry
    INTEGER NOT NULL, kind TEXT NOT NULL, cfr_part TEXT, number TEXT, heading TEXT, authority TEXT, source_note TEXT, reserved BOOLEAN NOT
    NULL, text_id BIGINT, PRIMARY KEY (edition, cfr_title, volume, entry), FOREIGN KEY(edition, cfr_title, volume) REFERENCES
    core.cfr_volume (edition, cfr_title, volume) ON DELETE CASCADE, FOREIGN KEY(text_id) REFERENCES core.cfr_text (text_id) )
    """,
    """
    CREATE INDEX IF NOT EXISTS cfr_unit_number_idx ON core.cfr_unit (cfr_title, number, edition)
    """,
    """
    CREATE INDEX IF NOT EXISTS cfr_unit_part_idx ON core.cfr_unit (cfr_title, cfr_part, edition)
    """,
    """
    CREATE INDEX IF NOT EXISTS cfr_unit_text_idx ON core.cfr_unit (text_id)
    """,
    """
    CREATE OR REPLACE VIEW core.cfr_section_history AS
    SELECT u.cfr_title, u.cfr_part, u.number, u.text_id, min(u.edition) AS first_edition, max(u.edition) AS last_edition, count(DISTINCT u.edition) AS editions,
    (array_agg(u.heading ORDER BY u.edition DESC))[1] AS heading FROM core.cfr_unit u WHERE u.kind = 'section' GROUP BY u.cfr_title, u.cfr_part, u.number, u.text_id
    """,
)


def upgrade() -> None:
    """Create the tables, empty, and the view that shows in which editions a text stood."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the retained files stay."""
    op.execute("DROP VIEW IF EXISTS core.cfr_section_history")
    for table in ("cfr_unit", "cfr_volume", "cfr_text"):
        op.execute(f"DROP TABLE IF EXISTS core.{table}")
