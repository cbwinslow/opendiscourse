"""Official federal election results, one line per candidate and total (FEC).

Revision ID: f5c8e3b1d694
Revises: e4b7d2a9c581
"""

from __future__ import annotations

from alembic import op

revision = "f5c8e3b1d694"
down_revision = "e4b7d2a9c581"
branch_labels = None
depends_on = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.election_line ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL, sheet TEXT
    NOT NULL, entry INTEGER NOT NULL, contest TEXT NOT NULL, kind TEXT NOT NULL, state TEXT, office TEXT, district TEXT, term TEXT,
    district_printed TEXT, fec_ids TEXT[], fec_id_printed TEXT, name TEXT, first_name TEXT, last_name TEXT, party TEXT, incumbent TEXT, label
    TEXT, primary_winner TEXT, general_winner TEXT, electoral_votes SMALLINT, election_date DATE, vacancy TEXT, notes TEXT, PRIMARY KEY (year,
    sheet, entry), CONSTRAINT election_line_kind_check CHECK (kind IN ('candidate', 'combined', 'total', 'repeat', 'note')), CONSTRAINT
    election_line_office_check CHECK (office IN ('H', 'S', 'P')), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS election_line_file_idx ON fact.election_line USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.election_vote ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL, sheet TEXT
    NOT NULL, entry INTEGER NOT NULL, stage TEXT NOT NULL, votes BIGINT, share NUMERIC, votes_printed TEXT, share_printed TEXT, PRIMARY KEY
    (year, sheet, entry, stage), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS election_vote_file_idx ON fact.election_vote USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.election_party ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL, state TEXT
    NOT NULL, code TEXT NOT NULL, party_name TEXT NOT NULL, PRIMARY KEY (year, state, code), FOREIGN KEY(file_no) REFERENCES
    fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS election_party_file_idx ON fact.election_party USING brin (file_no)
    """,
)


def upgrade() -> None:
    """Create the tables, empty."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the published files stay."""
    for table in ("election_party", "election_vote", "election_line"):
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
