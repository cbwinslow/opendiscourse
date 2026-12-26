"""Economic indicators of the Census Bureau: programs, what their codes mean, and every value.

Revision ID: a3d8e5b2c917
Revises: f1b9d3e7a268
"""

from __future__ import annotations

from alembic import op

revision = "a3d8e5b2c917"
down_revision = "f1b9d3e7a268"
branch_labels = None
depends_on = None

TABLES = ("economic_indicator_value", "economic_indicator_code", "economic_indicator_program")
STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.economic_indicator_program (
        file_no integer NOT NULL REFERENCES fact.statistics_file (file_no), source_line integer NOT NULL, program text NOT NULL,
        title text NOT NULL, frequency text NOT NULL, published_at timestamptz NOT NULL, notes text, PRIMARY KEY (program),
        CONSTRAINT economic_indicator_program_frequency_check CHECK (frequency IN ('month', 'quarter')))
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.economic_indicator_code (
        file_no integer NOT NULL REFERENCES fact.statistics_file (file_no), source_line integer NOT NULL, program text NOT NULL,
        kind text NOT NULL, code text NOT NULL, position smallint NOT NULL, parent_code text, title text NOT NULL, unit text, state_fips text,
        PRIMARY KEY (program, kind, code),
        CONSTRAINT economic_indicator_code_kind_check CHECK (kind IN ('category', 'measure', 'error', 'area')))
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.economic_indicator_value (
        file_no integer NOT NULL REFERENCES fact.statistics_file (file_no), source_line integer NOT NULL, program text NOT NULL,
        category_code text NOT NULL, measure_code text NOT NULL, area_code text NOT NULL, seasonally_adjusted boolean NOT NULL,
        period_start date NOT NULL, value numeric, status text,
        PRIMARY KEY (program, category_code, measure_code, area_code, seasonally_adjusted, period_start),
        CONSTRAINT economic_indicator_value_status_check CHECK ((value IS NULL) = (status IS NOT NULL)))
    """,
    *(f"CREATE INDEX IF NOT EXISTS {table}_file_idx ON fact.{table} USING brin (file_no)" for table in TABLES),
    # MHS ends in 2013 by its own title; its lines for 2014 hold test numbers such as 343434. They stay in the table and out of the view.
    """
    CREATE OR REPLACE VIEW fact.economic_indicator AS
    SELECT v.program, v.category_code, c.title AS category, v.measure_code, m.title AS measure, m.kind = 'error' AS is_error, m.unit,
           v.area_code, a.title AS area, a.state_fips, v.seasonally_adjusted, v.period_start, v.value, v.status
    FROM fact.economic_indicator_value v
    JOIN fact.economic_indicator_code c ON c.program = v.program AND c.kind = 'category' AND c.code = v.category_code
    JOIN fact.economic_indicator_code m ON m.program = v.program AND m.kind IN ('measure', 'error') AND m.code = v.measure_code
    JOIN fact.economic_indicator_code a ON a.program = v.program AND a.kind = 'area' AND a.code = v.area_code
    WHERE NOT (v.program = 'MHS' AND v.period_start >= '2014-01-01')
    """,
)


def upgrade() -> None:
    """Create the tables, empty, and the view that adds the words to each value."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the published files stay."""
    op.execute("DROP VIEW IF EXISTS fact.economic_indicator")
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
