"""Presidential nominations and treaties, with their actions, committees, nominees and hearings (Congress.gov).

Revision ID: a9c5e2d7f431
Revises: f5c8e3b1d694
"""

from __future__ import annotations

from alembic import op

revision = "a9c5e2d7f431"
down_revision = "f5c8e3b1d694"
branch_labels = None
depends_on = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS core.nomination ( congress SMALLINT NOT NULL, number INTEGER NOT NULL, part SMALLINT NOT NULL, citation TEXT NOT
    NULL, description TEXT, organization TEXT, received_date DATE, authority_date DATE, executive_calendar_number TEXT, is_civilian BOOLEAN NOT
    NULL, is_military BOOLEAN NOT NULL, is_privileged BOOLEAN NOT NULL, is_list BOOLEAN NOT NULL, latest_action_date DATE, latest_action_text
    TEXT, source_updated_at TIMESTAMP WITH TIME ZONE, source_artifact_id UUID NOT NULL, loaded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT
    NULL, PRIMARY KEY (congress, number, part), UNIQUE (congress, citation), FOREIGN KEY(source_artifact_id) REFERENCES ingest.artifact
    (artifact_id) )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.nomination_position ( congress SMALLINT NOT NULL, number INTEGER NOT NULL, part SMALLINT NOT NULL, entry
    INTEGER NOT NULL, position_title TEXT, organization TEXT, division TEXT, intro_text TEXT, nominee_count INTEGER, PRIMARY KEY (congress,
    number, part, entry), FOREIGN KEY(congress, number, part) REFERENCES core.nomination (congress, number, part) ON DELETE CASCADE )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.nominee ( congress SMALLINT NOT NULL, number INTEGER NOT NULL, part SMALLINT NOT NULL, entry INTEGER NOT
    NULL, position_entry INTEGER NOT NULL, ordinal INTEGER, prefix TEXT, first_name TEXT, middle_name TEXT, last_name TEXT, suffix TEXT, state
    TEXT, effective_date DATE, predecessor_name TEXT, corps_code TEXT, PRIMARY KEY (congress, number, part, entry), FOREIGN KEY(congress,
    number, part) REFERENCES core.nomination (congress, number, part) ON DELETE CASCADE )
    """,
    """
    CREATE INDEX IF NOT EXISTS nominee_last_name_idx ON core.nominee (last_name)
    """,
    """
    CREATE TABLE IF NOT EXISTS core.nomination_action ( congress SMALLINT NOT NULL, number INTEGER NOT NULL, part SMALLINT NOT NULL, entry
    INTEGER NOT NULL, action_date DATE, action_code TEXT, action_type TEXT, text TEXT, committee_codes TEXT[], PRIMARY KEY (congress, number,
    part, entry), FOREIGN KEY(congress, number, part) REFERENCES core.nomination (congress, number, part) ON DELETE CASCADE )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.nomination_committee ( congress SMALLINT NOT NULL, number INTEGER NOT NULL, part SMALLINT NOT NULL, entry
    INTEGER NOT NULL, committee_code TEXT, committee_name TEXT, committee_type TEXT, chamber TEXT, activity TEXT, activity_at TIMESTAMP WITH
    TIME ZONE, PRIMARY KEY (congress, number, part, entry), FOREIGN KEY(congress, number, part) REFERENCES core.nomination (congress, number,
    part) ON DELETE CASCADE )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.nomination_hearing ( congress SMALLINT NOT NULL, number INTEGER NOT NULL, part SMALLINT NOT NULL, entry
    INTEGER NOT NULL, chamber TEXT, citation TEXT, hearing_number INTEGER, part_number TEXT, hearing_date DATE, jacket_number INTEGER, PRIMARY
    KEY (congress, number, part, entry), FOREIGN KEY(congress, number, part) REFERENCES core.nomination (congress, number, part) ON DELETE
    CASCADE )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.treaty ( congress_received SMALLINT NOT NULL, number INTEGER NOT NULL, suffix TEXT NOT NULL,
    congress_considered SMALLINT, topic TEXT, transmitted_date DATE, in_force_date DATE, resolution_text TEXT, old_number TEXT,
    old_number_display TEXT, countries TEXT[] NOT NULL, index_terms TEXT[] NOT NULL, related_documents TEXT[] NOT NULL, source_updated_at
    TIMESTAMP WITH TIME ZONE, source_artifact_id UUID NOT NULL, loaded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, PRIMARY KEY
    (congress_received, number, suffix), FOREIGN KEY(source_artifact_id) REFERENCES ingest.artifact (artifact_id) )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.treaty_title ( congress_received SMALLINT NOT NULL, number INTEGER NOT NULL, suffix TEXT NOT NULL, entry
    INTEGER NOT NULL, title_type TEXT, title TEXT, PRIMARY KEY (congress_received, number, suffix, entry), FOREIGN KEY(congress_received,
    number, suffix) REFERENCES core.treaty (congress_received, number, suffix) ON DELETE CASCADE )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.treaty_action ( congress_received SMALLINT NOT NULL, number INTEGER NOT NULL, suffix TEXT NOT NULL, entry
    INTEGER NOT NULL, action_date DATE, action_code TEXT, action_type TEXT, text TEXT, committee_codes TEXT[], PRIMARY KEY (congress_received,
    number, suffix, entry), FOREIGN KEY(congress_received, number, suffix) REFERENCES core.treaty (congress_received, number, suffix) ON DELETE
    CASCADE )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.treaty_committee ( congress_received SMALLINT NOT NULL, number INTEGER NOT NULL, suffix TEXT NOT NULL, entry
    INTEGER NOT NULL, committee_code TEXT, committee_name TEXT, committee_type TEXT, chamber TEXT, activity TEXT, activity_at TIMESTAMP WITH
    TIME ZONE, PRIMARY KEY (congress_received, number, suffix, entry), FOREIGN KEY(congress_received, number, suffix) REFERENCES core.treaty
    (congress_received, number, suffix) ON DELETE CASCADE )
    """,
)
TABLES = ("treaty_committee", "treaty_action", "treaty_title", "treaty", "nomination_hearing", "nomination_committee", "nomination_action", "nominee", "nomination_position", "nomination")


def upgrade() -> None:
    """Create the tables, empty."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the retained replies stay."""
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS core.{table}")
