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
    """
    CREATE TABLE IF NOT EXISTS core.amendment_action ( amendment_congress INTEGER NOT NULL, amendment_type TEXT NOT NULL, amendment_number TEXT
    NOT NULL, entry INTEGER NOT NULL, action_date DATE, action_time TEXT, action_code TEXT, action_type TEXT, text TEXT, committee_codes TEXT[],
    vote_chamber TEXT,
    vote_congress SMALLINT, vote_session SMALLINT, vote_roll INTEGER, vote_at TIMESTAMP WITH TIME ZONE, source_artifact_id UUID NOT NULL,
    PRIMARY KEY (amendment_congress, amendment_type, amendment_number, entry), FOREIGN KEY(source_artifact_id) REFERENCES ingest.artifact
    (artifact_id) )
    """,
    """
    CREATE INDEX IF NOT EXISTS amendment_action_vote_idx ON core.amendment_action (vote_congress, vote_chamber, vote_session, vote_roll) WHERE
    vote_roll IS NOT NULL
    """,
    """
    CREATE TABLE IF NOT EXISTS core.amendment_cosponsor ( amendment_congress INTEGER NOT NULL, amendment_type TEXT NOT NULL, amendment_number
    TEXT NOT NULL, entry INTEGER NOT NULL, bioguide_id TEXT, name TEXT, party TEXT, state TEXT, district SMALLINT, sponsored_on DATE,
    is_original BOOLEAN, withdrawn_on DATE, source_artifact_id UUID NOT NULL, PRIMARY KEY (amendment_congress, amendment_type, amendment_number,
    entry), FOREIGN KEY(source_artifact_id) REFERENCES ingest.artifact (artifact_id) )
    """,
    """
    CREATE INDEX IF NOT EXISTS amendment_cosponsor_bioguide_idx ON core.amendment_cosponsor (bioguide_id)
    """,
    """
    CREATE TABLE IF NOT EXISTS core.amendment_text ( amendment_congress INTEGER NOT NULL, amendment_type TEXT NOT NULL, amendment_number TEXT
    NOT NULL, entry INTEGER NOT NULL, version_type TEXT, published_at TIMESTAMP WITH TIME ZONE, format TEXT, url TEXT, source_artifact_id UUID
    NOT NULL, PRIMARY KEY (amendment_congress, amendment_type, amendment_number, entry), FOREIGN KEY(source_artifact_id) REFERENCES
    ingest.artifact (artifact_id) )
    """,
)
TABLES = ("amendment_text", "amendment_cosponsor", "amendment_action", "treaty_committee", "treaty_action", "treaty_title", "treaty", "nomination_hearing", "nomination_committee", "nomination_action", "nominee", "nomination_position", "nomination")


def upgrade() -> None:
    """Create the tables, empty, and let an amendment change a treaty instead of a bill."""
    op.execute("ALTER TABLE core.bill_amendment ALTER COLUMN bill_id DROP NOT NULL, ADD COLUMN IF NOT EXISTS treaty_congress INTEGER, ADD COLUMN IF NOT EXISTS treaty_number INTEGER")
    op.execute("ALTER TABLE core.bill_amendment DROP CONSTRAINT IF EXISTS bill_amendment_changes_something")
    op.execute(
        "ALTER TABLE core.bill_amendment ADD CONSTRAINT bill_amendment_changes_something "
        "CHECK (bill_id IS NOT NULL OR (treaty_congress IS NOT NULL AND treaty_number IS NOT NULL))"
    )
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them and the amendments to treaties; the retained replies stay."""
    op.execute("DELETE FROM core.bill_amendment WHERE bill_id IS NULL")
    op.execute("ALTER TABLE core.bill_amendment DROP CONSTRAINT bill_amendment_changes_something, DROP COLUMN treaty_congress, DROP COLUMN treaty_number, ALTER COLUMN bill_id SET NOT NULL")
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS core.{table}")
