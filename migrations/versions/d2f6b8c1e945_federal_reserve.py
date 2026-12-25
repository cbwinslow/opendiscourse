"""Statistical releases of the Federal Reserve Board: series, their groups and attributes, and every value.

Revision ID: d2f6b8c1e945
Revises: c8e3a5f1d704
"""

from __future__ import annotations

from alembic import op

revision = "d2f6b8c1e945"
down_revision = "c8e3a5f1d704"
branch_labels = None
depends_on = None

TABLES = ("federal_reserve_value", "federal_reserve_attribute", "federal_reserve_group", "federal_reserve_series")
STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.federal_reserve_series (
        file_no integer NOT NULL REFERENCES fact.statistics_file (file_no), source_line integer NOT NULL, release text NOT NULL,
        series_code text NOT NULL, title text NOT NULL, description text, frequency text NOT NULL, unit text NOT NULL,
        multiplier numeric NOT NULL, currency text, PRIMARY KEY (release, series_code))
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.federal_reserve_group (
        file_no integer NOT NULL REFERENCES fact.statistics_file (file_no), source_line integer NOT NULL, release text NOT NULL,
        group_code text NOT NULL, series_code text NOT NULL, title text NOT NULL, PRIMARY KEY (release, group_code, series_code))
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.federal_reserve_attribute (
        file_no integer NOT NULL REFERENCES fact.statistics_file (file_no), source_line integer NOT NULL, release text NOT NULL,
        series_code text NOT NULL, attribute text NOT NULL, code text NOT NULL, meaning text, PRIMARY KEY (release, series_code, attribute))
    """,
    "CREATE INDEX IF NOT EXISTS federal_reserve_attribute_code_idx ON fact.federal_reserve_attribute (release, attribute, code)",
    """
    CREATE TABLE IF NOT EXISTS fact.federal_reserve_value (
        file_no integer NOT NULL REFERENCES fact.statistics_file (file_no), source_line integer NOT NULL, release text NOT NULL,
        series_code text NOT NULL, period_end date NOT NULL, value numeric, status text, PRIMARY KEY (release, series_code, period_end),
        CONSTRAINT federal_reserve_value_status_check CHECK ((value IS NULL) = (status IS NOT NULL)))
    """,
    *(f"CREATE INDEX IF NOT EXISTS {table}_file_idx ON fact.{table} USING brin (file_no)" for table in TABLES),
    """
    CREATE OR REPLACE VIEW fact.federal_reserve AS
    SELECT v.release, v.series_code, s.title, s.frequency, v.period_end, v.value, s.unit, trim_scale(v.value * s.multiplier) AS amount, v.status
    FROM fact.federal_reserve_value v JOIN fact.federal_reserve_series s USING (release, series_code)
    """,
)


def upgrade() -> None:
    """Create the tables, empty, and the view that adds the description and the full amount to each value."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the published files stay."""
    op.execute("DROP VIEW IF EXISTS fact.federal_reserve")
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
