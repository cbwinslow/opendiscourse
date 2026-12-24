"""Tax returns that moved between counties since 1991 (IRS).

Revision ID: d1a6c3f8b249
Revises: c9f4a1e7b538
"""

from __future__ import annotations

from alembic import op

revision = "d1a6c3f8b249"
down_revision = "c9f4a1e7b538"
branch_labels = None
depends_on = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.county_migration ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL, direction
    TEXT NOT NULL, state_fips TEXT NOT NULL, county_fips TEXT NOT NULL, other_state_fips TEXT NOT NULL, other_county_fips TEXT NOT NULL, part
    SMALLINT NOT NULL, withheld BOOLEAN NOT NULL, postal TEXT NOT NULL, name TEXT NOT NULL, returns INTEGER, people INTEGER, income_thousands
    BIGINT, median_income INTEGER, PRIMARY KEY (state_fips, county_fips, year, direction, other_state_fips, other_county_fips, part), CONSTRAINT
    county_migration_direction_check CHECK (direction IN ('in', 'out')), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS county_migration_file_idx ON fact.county_migration USING brin (file_no)
    """,
)


def upgrade() -> None:
    """Create the table, empty."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove it; the published files stay."""
    op.execute("DROP TABLE IF EXISTS fact.county_migration")
