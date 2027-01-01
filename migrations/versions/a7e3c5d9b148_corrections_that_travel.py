"""Corrections that travel with the database: known errors of publishers, people with two records, and the whole record a join removed.

Revision ID: a7e3c5d9b148
Revises: e1c7d4b9a352
"""

from __future__ import annotations

from alembic import op

revision = "a7e3c5d9b148"
down_revision = "e1c7d4b9a352"
branch_labels = None
depends_on = None

STATEMENTS = (
    "ALTER TABLE ingest.person_merge ADD COLUMN IF NOT EXISTS duplicate_record JSONB",
    "COMMENT ON COLUMN ingest.person_merge.duplicate_record IS 'The joined record as it was: its core.person row, its identifiers, and the name assertions that gave way to those of the kept record.'",
    """CREATE TABLE IF NOT EXISTS core.known_error (
      error_id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL, record TEXT NOT NULL, published TEXT NOT NULL, correct TEXT NOT NULL,
      evidence TEXT[] NOT NULL, note TEXT, found_on DATE NOT NULL, reported TEXT)""",
    "COMMENT ON TABLE core.known_error IS 'Errors that publishers printed. The rows in other tables stay as published; this says what the better source says (inventory/corrections/known_errors.yaml).'",
    """CREATE TABLE IF NOT EXISTS core.person_double (
      joined_id TEXT PRIMARY KEY, kept_id TEXT NOT NULL, state TEXT NOT NULL, name TEXT NOT NULL,
      status TEXT NOT NULL CHECK (status IN ('confirmed', 'likely', 'review')), outside_source TEXT, source_was TEXT, reason TEXT)""",
    "COMMENT ON TABLE core.person_double IS 'State politicians for whom OpenStates once had two or more records. Only confirmed ones are joined here; the others may still be two rows in core.person.'",
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS core.person_double")
    op.execute("DROP TABLE IF EXISTS core.known_error")
    op.execute("ALTER TABLE ingest.person_merge DROP COLUMN IF EXISTS duplicate_record")
