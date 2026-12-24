"""What every election office reported to the Election Administration and Voting Survey, 2008-2024.

Revision ID: d4e8b1a6c793
Revises: c7a2e9f4b581
"""

from __future__ import annotations

from alembic import op

revision = "d4e8b1a6c793"
down_revision = "c7a2e9f4b581"
branch_labels = None
depends_on = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.election_survey_area ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL,
    edition SMALLINT NOT NULL, part TEXT NOT NULL, area TEXT NOT NULL, copy SMALLINT NOT NULL, state TEXT NOT NULL, name TEXT, county_fips TEXT,
    local_code TEXT, fips_code_printed TEXT, PRIMARY KEY (year, edition, part, area, copy), CONSTRAINT election_survey_area_edition_check CHECK
    (edition IN (1, 2)), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS election_survey_area_county_idx ON fact.election_survey_area (county_fips, year)
    """,
    """
    CREATE INDEX IF NOT EXISTS election_survey_area_file_idx ON fact.election_survey_area USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.election_survey_answer ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL,
    edition SMALLINT NOT NULL, area TEXT NOT NULL, copy SMALLINT NOT NULL, item TEXT NOT NULL, value NUMERIC, reason TEXT, printed TEXT, PRIMARY
    KEY (year, item, area, copy, edition), CONSTRAINT election_survey_answer_reason_check CHECK (reason IN ('not_available', 'not_applicable',
    'skipped', 'unexplained')), CONSTRAINT election_survey_answer_one_check CHECK (num_nonnulls(value, reason, printed) > 0 AND num_nonnulls(value, reason) <
    2), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS election_survey_answer_file_idx ON fact.election_survey_answer USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.election_survey_item ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL, item
    TEXT NOT NULL, title TEXT, answers TEXT, published_valid INTEGER, PRIMARY KEY (year, item), FOREIGN KEY(file_no) REFERENCES
    fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS election_survey_item_file_idx ON fact.election_survey_item USING brin (file_no)
    """,
)


def upgrade() -> None:
    """Create the tables, empty."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the published files stay."""
    for table in ("election_survey_item", "election_survey_answer", "election_survey_area"):
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
