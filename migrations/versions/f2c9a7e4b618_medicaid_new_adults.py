"""Medicaid's new adult group (Public Law 111-148, section 2001): people by state and month, spending by state and quarter (CMS).

Revision ID: f2c9a7e4b618
Revises: b4e9c2d7f135
"""

from __future__ import annotations

from alembic import op

revision = "f2c9a7e4b618"
down_revision = "b4e9c2d7f135"
branch_labels = None
depends_on = None

TABLES = ("medicaid_new_adult_enrollment", "medicaid_new_adult_enrollment_nation", "medicaid_new_adult_spending", "medicaid_new_adult_spending_nation")
STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.medicaid_new_adult_enrollment ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, state_fips TEXT NOT NULL, month DATE NOT NULL, name TEXT NOT NULL,
    medicaid BIGINT, new_adults BIGINT, newly_eligible BIGINT, not_newly_eligible BIGINT,
    not_applicable TEXT[], updated_year SMALLINT NOT NULL, updated_month SMALLINT NOT NULL, note TEXT,
    PRIMARY KEY (state_fips, month), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.medicaid_new_adult_enrollment_nation ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, month DATE NOT NULL,
    medicaid BIGINT, new_adults BIGINT, newly_eligible BIGINT, not_newly_eligible BIGINT,
    not_applicable TEXT[], updated_year SMALLINT NOT NULL, updated_month SMALLINT NOT NULL, note TEXT,
    PRIMARY KEY (month), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.medicaid_new_adult_spending ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, state_fips TEXT NOT NULL, quarter_end DATE NOT NULL, name TEXT NOT NULL,
    medicaid_total BIGINT, medicaid_federal BIGINT, new_adults_total BIGINT, new_adults_federal BIGINT, newly_eligible_total BIGINT, newly_eligible_federal BIGINT, not_newly_eligible_total BIGINT, not_newly_eligible_federal BIGINT,
    not_applicable TEXT[], updated_year SMALLINT NOT NULL, updated_month SMALLINT NOT NULL, note TEXT,
    PRIMARY KEY (state_fips, quarter_end), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.medicaid_new_adult_spending_nation ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, quarter_end DATE NOT NULL,
    medicaid_total BIGINT, medicaid_federal BIGINT, new_adults_total BIGINT, new_adults_federal BIGINT, newly_eligible_total BIGINT, newly_eligible_federal BIGINT, not_newly_eligible_total BIGINT, not_newly_eligible_federal BIGINT,
    not_applicable TEXT[], updated_year SMALLINT NOT NULL, updated_month SMALLINT NOT NULL, note TEXT,
    PRIMARY KEY (quarter_end), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    *(f"CREATE INDEX IF NOT EXISTS {table}_file_idx ON fact.{table} USING brin (file_no)" for table in TABLES),
    """
    COMMENT ON TABLE fact.medicaid_new_adult_enrollment IS 'People in Medicaid and in its new adult group, by state and month (CMS). No number: not reported, or N/A where not_applicable names the column.'
    """,
    "COMMENT ON TABLE fact.medicaid_new_adult_enrollment_nation IS 'The national row of the same file, kept apart so that a sum over states is right. CMS prints none for October 2016 to September 2017.'",
    """
    COMMENT ON TABLE fact.medicaid_new_adult_spending IS 'Dollars spent on Medicaid and on its new adult group, by state and quarter (CMS-64). Corrections of earlier quarters can make an amount negative.'
    """,
    "COMMENT ON TABLE fact.medicaid_new_adult_spending_nation IS 'The national row of the same file, kept apart so that a sum over states is right.'",
    """
    CREATE OR REPLACE VIEW fact.medicaid_new_adult_start AS
    SELECT state_fips, min(month) FILTER (WHERE new_adults > 0) AS first_month, max(month) FILTER (WHERE new_adults > 0) AS last_month,
      count(*) FILTER (WHERE new_adults > 0) AS months_with_people
    FROM fact.medicaid_new_adult_enrollment GROUP BY state_fips
    """,
    """
    COMMENT ON VIEW fact.medicaid_new_adult_start IS 'First month in which each state reports people in the new adult group; empty where it never has. Derived: CMS does not print a start date. January 2014 is where the file begins.'
    """,
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS fact.medicaid_new_adult_start")
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
