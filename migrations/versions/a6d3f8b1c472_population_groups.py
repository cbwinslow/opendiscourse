"""Detailed race, ethnicity and tribe counts of the 2020 census (Detailed DHC-A and DHC-B), with their groups and lines.

Revision ID: a6d3f8b1c472
Revises: f3b8d6a1e924
"""

from __future__ import annotations

from alembic import op

revision = "a6d3f8b1c472"
down_revision = "f3b8d6a1e924"
branch_labels = None
depends_on = None

TABLES = ("population_group", "population_group_line", "population_group_count")
STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.population_group ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, census_year SMALLINT NOT NULL,
    group_code TEXT NOT NULL, group_name TEXT NOT NULL, heading TEXT NOT NULL, race_codes TEXT NOT NULL, regional BOOLEAN NOT NULL,
    PRIMARY KEY (census_year, group_code), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.population_group_line ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, census_year SMALLINT NOT NULL,
    table_id TEXT NOT NULL, line_no SMALLINT NOT NULL, title TEXT NOT NULL, label TEXT NOT NULL, sex SMALLINT, age_from SMALLINT, age_to SMALLINT,
    PRIMARY KEY (census_year, table_id, line_no), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.population_group_count ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, census_year SMALLINT NOT NULL,
    table_id TEXT NOT NULL, group_code TEXT NOT NULL, line_no SMALLINT NOT NULL, geoid TEXT NOT NULL, figure INTEGER,
    PRIMARY KEY (census_year, table_id, group_code, line_no, geoid), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    "CREATE INDEX IF NOT EXISTS population_group_count_geoid_idx ON fact.population_group_count (geoid)",
    *(f"CREATE INDEX IF NOT EXISTS {table}_file_idx ON fact.{table} USING brin (file_no)" for table in TABLES),
    """
    COMMENT ON TABLE fact.population_group_count IS 'People (T01, T02) or homes (T03, T04) of one race, ethnicity or tribe group in one area.
    NULL = withheld by Census. No row = not published. Neither is zero. Counts carry random noise, so areas and groups do not add up.'
    """,
)


def upgrade() -> None:
    """Create the three tables, empty."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the files stay and can be loaded again."""
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
