"""BEA national accounts and fixed assets: every series, where it is printed, and its values by year, quarter and month.

Revision ID: b6d1f8a3c927
Revises: a4c9e1f7b382
"""

from __future__ import annotations

from alembic import op

revision = "b6d1f8a3c927"
down_revision = "a4c9e1f7b382"
branch_labels = None
depends_on = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.national_account_table ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, table_id TEXT NOT NULL,
    title TEXT NOT NULL, PRIMARY KEY (table_id), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS national_account_table_file_idx ON fact.national_account_table USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.national_account_series ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, series_code TEXT NOT
    NULL, label TEXT NOT NULL, metric TEXT NOT NULL, calculation TEXT NOT NULL, scale SMALLINT NOT NULL, parents TEXT[], PRIMARY KEY
    (series_code), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS national_account_series_file_idx ON fact.national_account_series USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.national_account_line ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, table_id TEXT NOT NULL,
    line_no SMALLINT NOT NULL, series_code TEXT NOT NULL, PRIMARY KEY (table_id, line_no, series_code), FOREIGN KEY(file_no) REFERENCES
    fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS national_account_line_file_idx ON fact.national_account_line USING brin (file_no)
    """,
    """
    CREATE INDEX IF NOT EXISTS national_account_line_series_idx ON fact.national_account_line (series_code)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.national_account_value ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, series_code TEXT NOT
    NULL, frequency TEXT NOT NULL, period_start DATE NOT NULL, value NUMERIC NOT NULL, PRIMARY KEY (series_code, frequency, period_start),
    CONSTRAINT national_account_value_frequency_check CHECK (frequency IN ('A', 'Q', 'M')), FOREIGN KEY(file_no) REFERENCES
    fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS national_account_value_file_idx ON fact.national_account_value USING brin (file_no)
    """,
    """
    CREATE OR REPLACE VIEW fact.national_account AS
    SELECT v.series_code, s.label, s.metric, s.calculation, v.frequency, v.period_start, v.value,
      CASE WHEN s.scale = 0 THEN v.value ELSE trim_scale(v.value * power(10::numeric, -s.scale)) END AS amount
    FROM fact.national_account_value v JOIN fact.national_account_series s USING (series_code)
    """,
)


def upgrade() -> None:
    """Create the tables, empty, and the view that adds the description and the full amount to each value."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the published files stay."""
    op.execute("DROP VIEW IF EXISTS fact.national_account")
    for table in ("national_account_value", "national_account_line", "national_account_series", "national_account_table"):
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
