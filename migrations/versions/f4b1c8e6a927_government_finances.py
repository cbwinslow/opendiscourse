"""State and local government finances: governments, amounts, state totals and county areas.

Revision ID: f4b1c8e6a927
Revises: e2f7a9d4c813
"""

from __future__ import annotations

from alembic import op

revision = "f4b1c8e6a927"
down_revision = "e2f7a9d4c813"
branch_labels = None
depends_on = None

TABLES = ("government_finance_code", "government_finance_county_area", "government_finance_county", "government_finance_total", "government_finance_item", "government_finance_unit")

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.government_finance_unit (file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL,
    government_id TEXT NOT NULL, state_fips TEXT NOT NULL, government_type SMALLINT NOT NULL, name TEXT NOT NULL, county_name TEXT, county_fips
    TEXT, place_fips TEXT, population INTEGER, population_year TEXT, enrollment INTEGER, enrollment_year TEXT, district_function TEXT,
    school_level TEXT, fiscal_year_end TEXT, unexplained TEXT, printed_after_place TEXT, PRIMARY KEY (year, government_id), FOREIGN KEY(file_no)
    REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS government_finance_unit_file_idx ON fact.government_finance_unit USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.government_finance_item (file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL,
    government_id TEXT NOT NULL, state_fips TEXT NOT NULL, item_code TEXT NOT NULL, amount BIGINT NOT NULL, data_year SMALLINT, flag
    TEXT, PRIMARY KEY (year, government_id, item_code), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS government_finance_item_file_idx ON fact.government_finance_item USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.government_finance_total (file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL,
    edition TEXT NOT NULL, state_fips TEXT NOT NULL, level_code SMALLINT NOT NULL, item_code TEXT NOT NULL, amount BIGINT, variation_pct
    NUMERIC(12, 2), PRIMARY KEY (year, edition, state_fips, level_code, item_code), FOREIGN KEY(file_no) REFERENCES fact.statistics_file
    (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS government_finance_total_file_idx ON fact.government_finance_total USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.government_finance_county (file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL,
    census_county TEXT NOT NULL, state_fips TEXT NOT NULL, item_code TEXT NOT NULL, amount BIGINT NOT NULL, PRIMARY KEY (year, census_county,
    item_code), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS government_finance_county_file_idx ON fact.government_finance_county USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.government_finance_county_area (file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT
    NULL, census_county TEXT NOT NULL, name TEXT NOT NULL, postal TEXT NOT NULL, population_year SMALLINT NOT NULL, population INTEGER,
    county_geoid TEXT NOT NULL, PRIMARY KEY (year, census_county), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS government_finance_county_area_file_idx ON fact.government_finance_county_area USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.government_finance_code (item_code TEXT NOT NULL, title TEXT NOT NULL, documented_in SMALLINT NOT NULL,
    PRIMARY KEY (item_code) )
    """,
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
