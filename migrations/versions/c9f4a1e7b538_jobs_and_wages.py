"""County jobs and wages since 1990 (BLS QCEW), their code lists, and the view that hides withheld figures.

Revision ID: c9f4a1e7b538
Revises: b3e8f6d1a472
"""

from __future__ import annotations

from alembic import op

revision = "c9f4a1e7b538"
down_revision = "b3e8f6d1a472"
branch_labels = None
depends_on = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.jobs_and_wages_year ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, area_fips TEXT NOT NULL,
    own_code TEXT NOT NULL, industry_code TEXT NOT NULL, agglvl_code TEXT NOT NULL, size_code TEXT NOT NULL, year INTEGER NOT NULL,
    disclosure_code TEXT, annual_avg_estabs BIGINT NOT NULL, annual_avg_emplvl BIGINT NOT NULL, total_annual_wages BIGINT NOT NULL,
    taxable_annual_wages BIGINT NOT NULL, annual_contributions BIGINT NOT NULL, annual_avg_wkly_wage BIGINT NOT NULL, avg_annual_pay BIGINT NOT
    NULL, lq_disclosure_code TEXT, lq_annual_avg_estabs NUMERIC(14, 2) NOT NULL, lq_annual_avg_emplvl NUMERIC(14, 2) NOT NULL,
    lq_total_annual_wages NUMERIC(14, 2) NOT NULL, lq_taxable_annual_wages NUMERIC(14, 2) NOT NULL, lq_annual_contributions NUMERIC(14, 2) NOT
    NULL, lq_annual_avg_wkly_wage NUMERIC(14, 2) NOT NULL, lq_avg_annual_pay NUMERIC(14, 2) NOT NULL, oty_disclosure_code TEXT,
    oty_annual_avg_estabs_chg BIGINT NOT NULL, oty_annual_avg_estabs_pct_chg NUMERIC(14, 1) NOT NULL, oty_annual_avg_emplvl_chg BIGINT NOT NULL,
    oty_annual_avg_emplvl_pct_chg NUMERIC(14, 1) NOT NULL, oty_total_annual_wages_chg BIGINT NOT NULL, oty_total_annual_wages_pct_chg
    NUMERIC(14, 1) NOT NULL, oty_taxable_annual_wages_chg BIGINT NOT NULL, oty_taxable_annual_wages_pct_chg NUMERIC(14, 1) NOT NULL,
    oty_annual_contributions_chg BIGINT NOT NULL, oty_annual_contributions_pct_chg NUMERIC(14, 1) NOT NULL, oty_annual_avg_wkly_wage_chg BIGINT
    NOT NULL, oty_annual_avg_wkly_wage_pct_chg NUMERIC(14, 1) NOT NULL, oty_avg_annual_pay_chg BIGINT NOT NULL, oty_avg_annual_pay_pct_chg
    NUMERIC(14, 1) NOT NULL, PRIMARY KEY (year, area_fips, industry_code, own_code, size_code) )
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.jobs_and_wages_code ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, kind TEXT NOT NULL, code TEXT
    NOT NULL, title TEXT NOT NULL, PRIMARY KEY (kind, code), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS jobs_and_wages_code_file_idx ON fact.jobs_and_wages_code USING brin (file_no)
    """,
    """
    CREATE OR REPLACE VIEW fact.jobs_and_wages AS SELECT year, area_fips, own_code, industry_code, agglvl_code, size_code, disclosure_code,
    annual_avg_estabs, CASE WHEN disclosure_code IS NULL THEN annual_avg_emplvl END AS annual_avg_emplvl, CASE WHEN disclosure_code IS NULL THEN
    total_annual_wages END AS total_annual_wages, CASE WHEN disclosure_code IS NULL THEN taxable_annual_wages END AS taxable_annual_wages, CASE
    WHEN disclosure_code IS NULL THEN annual_contributions END AS annual_contributions, CASE WHEN disclosure_code IS NULL THEN
    annual_avg_wkly_wage END AS annual_avg_wkly_wage, CASE WHEN disclosure_code IS NULL THEN avg_annual_pay END AS avg_annual_pay,
    lq_disclosure_code, lq_annual_avg_estabs, CASE WHEN lq_disclosure_code IS NULL THEN lq_annual_avg_emplvl END AS lq_annual_avg_emplvl, CASE
    WHEN lq_disclosure_code IS NULL THEN lq_total_annual_wages END AS lq_total_annual_wages, CASE WHEN lq_disclosure_code IS NULL THEN
    lq_taxable_annual_wages END AS lq_taxable_annual_wages, CASE WHEN lq_disclosure_code IS NULL THEN lq_annual_contributions END AS
    lq_annual_contributions, CASE WHEN lq_disclosure_code IS NULL THEN lq_annual_avg_wkly_wage END AS lq_annual_avg_wkly_wage, CASE WHEN
    lq_disclosure_code IS NULL THEN lq_avg_annual_pay END AS lq_avg_annual_pay, oty_disclosure_code, oty_annual_avg_estabs_chg,
    oty_annual_avg_estabs_pct_chg, CASE WHEN oty_disclosure_code IS NULL THEN oty_annual_avg_emplvl_chg END AS oty_annual_avg_emplvl_chg, CASE
    WHEN oty_disclosure_code IS NULL THEN oty_annual_avg_emplvl_pct_chg END AS oty_annual_avg_emplvl_pct_chg, CASE WHEN oty_disclosure_code IS
    NULL THEN oty_total_annual_wages_chg END AS oty_total_annual_wages_chg, CASE WHEN oty_disclosure_code IS NULL THEN
    oty_total_annual_wages_pct_chg END AS oty_total_annual_wages_pct_chg, CASE WHEN oty_disclosure_code IS NULL THEN
    oty_taxable_annual_wages_chg END AS oty_taxable_annual_wages_chg, CASE WHEN oty_disclosure_code IS NULL THEN
    oty_taxable_annual_wages_pct_chg END AS oty_taxable_annual_wages_pct_chg, CASE WHEN oty_disclosure_code IS NULL THEN
    oty_annual_contributions_chg END AS oty_annual_contributions_chg, CASE WHEN oty_disclosure_code IS NULL THEN
    oty_annual_contributions_pct_chg END AS oty_annual_contributions_pct_chg, CASE WHEN oty_disclosure_code IS NULL THEN
    oty_annual_avg_wkly_wage_chg END AS oty_annual_avg_wkly_wage_chg, CASE WHEN oty_disclosure_code IS NULL THEN
    oty_annual_avg_wkly_wage_pct_chg END AS oty_annual_avg_wkly_wage_pct_chg, CASE WHEN oty_disclosure_code IS NULL THEN oty_avg_annual_pay_chg
    END AS oty_avg_annual_pay_chg, CASE WHEN oty_disclosure_code IS NULL THEN oty_avg_annual_pay_pct_chg END AS oty_avg_annual_pay_pct_chg,
    file_no, source_line FROM fact.jobs_and_wages_year
    """,
    """
    COMMENT ON VIEW fact.jobs_and_wages IS 'BLS yearly jobs and wages. NULL = withheld by BLS to protect an employer (disclosure code N), not zero.
    Rows overlap: filter agglvl_code before adding anything up (70 = county total, 50 = state total).'
    """,
)


def upgrade() -> None:
    """Create the tables, empty and uncompressed, and the view."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the published files stay."""
    op.execute("DROP VIEW IF EXISTS fact.jobs_and_wages")
    op.execute("DROP TABLE IF EXISTS fact.jobs_and_wages_year")
    op.execute("DROP TABLE IF EXISTS fact.jobs_and_wages_code")
