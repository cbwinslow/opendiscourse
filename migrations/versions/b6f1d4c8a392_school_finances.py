"""Revenue, spending and debt of every public school system since fiscal year 1992 (Census).

Revision ID: b6f1d4c8a392
Revises: a9c5e2d7f431
"""

from __future__ import annotations

from alembic import op

revision = "b6f1d4c8a392"
down_revision = "a9c5e2d7f431"
branch_labels = None
depends_on = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.school_finance ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL, state_fips
    TEXT NOT NULL, system_id TEXT NOT NULL, idcensus TEXT, name TEXT NOT NULL, county_fips TEXT, nces_id TEXT, government_type TEXT NOT NULL,
    school_level TEXT, cbsa TEXT, csa TEXT, data_year TEXT, weight NUMERIC, v33 INTEGER, totalrev INTEGER, tfedrev INTEGER, c14 INTEGER, c15
    INTEGER, c19 INTEGER, c22 INTEGER, c23 INTEGER, c26 INTEGER, c27 INTEGER, b11 INTEGER, c20 INTEGER, c25 INTEGER, c36 INTEGER, b10 INTEGER,
    b12 INTEGER, b14 INTEGER, b13 INTEGER, tstrev INTEGER, c01 INTEGER, c04 INTEGER, c05 INTEGER, c06 INTEGER, c07 INTEGER, c08 INTEGER, c09
    INTEGER, c10 INTEGER, c11 INTEGER, c12 INTEGER, c13 INTEGER, c24 INTEGER, c35 INTEGER, c38 INTEGER, c39 INTEGER, tlocrev INTEGER, t02
    INTEGER, t06 INTEGER, t09 INTEGER, t15 INTEGER, t40 INTEGER, t99 INTEGER, d11 INTEGER, d23 INTEGER, a07 INTEGER, a08 INTEGER, a09 INTEGER,
    a11 INTEGER, a13 INTEGER, a15 INTEGER, a20 INTEGER, a40 INTEGER, u11 INTEGER, u22 INTEGER, u30 INTEGER, u50 INTEGER, u97 INTEGER, totalexp
    INTEGER, tcurelsc INTEGER, tcurinst INTEGER, e13 INTEGER, j13 INTEGER, j12 INTEGER, j14 INTEGER, v91 INTEGER, v92 INTEGER, tcurssvc INTEGER,
    e17 INTEGER, e07 INTEGER, e08 INTEGER, e09 INTEGER, v40 INTEGER, v45 INTEGER, v90 INTEGER, v85 INTEGER, j17 INTEGER, j07 INTEGER, j08
    INTEGER, j09 INTEGER, j40 INTEGER, j45 INTEGER, j90 INTEGER, j11 INTEGER, j96 INTEGER, tcuroth INTEGER, e11 INTEGER, v60 INTEGER, v65
    INTEGER, j10 INTEGER, j97 INTEGER, nonelsec INTEGER, v70 INTEGER, v75 INTEGER, v80 INTEGER, j98 INTEGER, tcapout INTEGER, f12 INTEGER, g15
    INTEGER, k09 INTEGER, k10 INTEGER, k11 INTEGER, j99 INTEGER, l12 INTEGER, m12 INTEGER, q11 INTEGER, i86 INTEGER, z32 INTEGER, z33 INTEGER,
    v11 INTEGER, v13 INTEGER, v15 INTEGER, v17 INTEGER, v21 INTEGER, v23 INTEGER, v37 INTEGER, v29 INTEGER, z34 INTEGER, v10 INTEGER, v12
    INTEGER, v14 INTEGER, v16 INTEGER, v18 INTEGER, v22 INTEGER, v24 INTEGER, v38 INTEGER, v30 INTEGER, v32 INTEGER, _19h INTEGER, _21f INTEGER,
    _31f INTEGER, _41f INTEGER, _61v INTEGER, _66v INTEGER, w01 INTEGER, w31 INTEGER, w61 INTEGER, ar1 INTEGER, ar1a INTEGER, ar1b INTEGER, ar2
    INTEGER, ar2a INTEGER, ar3 INTEGER, ar6 INTEGER, ar6a INTEGER, ae1 INTEGER, ae1a INTEGER, ae1b INTEGER, ae1c INTEGER, ae1d INTEGER, ae1e
    INTEGER, ae1f INTEGER, ae1g INTEGER, ae2 INTEGER, ae2a INTEGER, ae2b INTEGER, ae2c INTEGER, ae2d INTEGER, ae2e INTEGER, ae2f INTEGER, ae2g
    INTEGER, ae3 INTEGER, ae4 INTEGER, ae4a INTEGER, ae4b INTEGER, ae4c INTEGER, ae4d INTEGER, ae4e INTEGER, ae4f INTEGER, ae4g INTEGER, ae5
    INTEGER, ae6 INTEGER, ae7 INTEGER, ae8 INTEGER, ar4 INTEGER, ar5 INTEGER, c16 INTEGER, c17 INTEGER, c18 INTEGER, j85 INTEGER, v35 INTEGER,
    v50 INTEGER, v55 INTEGER, j15 INTEGER, v19 INTEGER, v25 INTEGER, v27 INTEGER, v20 INTEGER, v26 INTEGER, v28 INTEGER, PRIMARY KEY
    (state_fips, system_id, year), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS school_finance_file_idx ON fact.school_finance USING brin (file_no)
    """,
    """
    CREATE INDEX IF NOT EXISTS school_finance_nces_idx ON fact.school_finance (nces_id, year)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.school_finance_flag ( file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL,
    state_fips TEXT NOT NULL, system_id TEXT NOT NULL, flag TEXT NOT NULL, items TEXT[] NOT NULL, PRIMARY KEY (state_fips, system_id, year,
    flag), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS school_finance_flag_file_idx ON fact.school_finance_flag USING brin (file_no)
    """,
    "COMMENT ON COLUMN fact.school_finance.v33 IS 'Fall membership (pupils)'",
    "COMMENT ON COLUMN fact.school_finance.totalrev IS 'Total elementary-secondary revenue'",
    "COMMENT ON COLUMN fact.school_finance.tfedrev IS 'Total revenue from federal sources'",
    "COMMENT ON COLUMN fact.school_finance.c14 IS 'Federal revenue through the state - Title I'",
    "COMMENT ON COLUMN fact.school_finance.c15 IS 'Federal revenue through the state - IDEA, Part B, Sections 611 and 619 - Special Education Grants to States and Preschool Grants'",
    "COMMENT ON COLUMN fact.school_finance.c19 IS 'Federal revenue through the state - Career and technical education'",
    "COMMENT ON COLUMN fact.school_finance.c22 IS 'Federal revenue through the state - Title II, Part A - Supporting Effective Instruction'",
    "COMMENT ON COLUMN fact.school_finance.c23 IS 'Federal revenue through the state - Title IV, Part A, Subpart 1, Section 4105 - Student Support and Academic Enrichment Grants'",
    "COMMENT ON COLUMN fact.school_finance.c26 IS 'Federal revenue through the state - Title IV, Part B - 21st Century Community Learning Centers'",
    "COMMENT ON COLUMN fact.school_finance.c27 IS 'Federal revenue through the state - Title V, Part B, Subpart 2 - Rural and Low-Income School Program'",
    "COMMENT ON COLUMN fact.school_finance.b11 IS 'Federal revenue through the state - Title III, Part A - English Language Acquisition State Grants'",
    "COMMENT ON COLUMN fact.school_finance.c20 IS 'Federal revenue through the state - All other'",
    "COMMENT ON COLUMN fact.school_finance.c25 IS 'Federal revenue through the state - School meal programs - Child Nutrition Act'",
    "COMMENT ON COLUMN fact.school_finance.c36 IS 'Federal revenue - Nonspecified'",
    "COMMENT ON COLUMN fact.school_finance.b10 IS 'Direct federal revenue - Title VII - Impact Aid'",
    "COMMENT ON COLUMN fact.school_finance.b12 IS 'Direct federal revenue - Title VI - Indian, Native Hawaiian, and Alaska Native Education'",
    "COMMENT ON COLUMN fact.school_finance.b14 IS 'Direct federal revenue - Title V, Part B, Subpart 1 - Small, Rural School Achievement Program'",
    "COMMENT ON COLUMN fact.school_finance.b13 IS 'Direct federal revenue - All other'",
    "COMMENT ON COLUMN fact.school_finance.tstrev IS 'Total revenue from state sources'",
    "COMMENT ON COLUMN fact.school_finance.c01 IS 'State revenue - General formula assistance'",
    "COMMENT ON COLUMN fact.school_finance.c04 IS 'State revenue - Staff improvement programs'",
    "COMMENT ON COLUMN fact.school_finance.c05 IS 'State revenue - Special education programs'",
    "COMMENT ON COLUMN fact.school_finance.c06 IS 'State revenue - Compensatory and basic skills attainment programs'",
    "COMMENT ON COLUMN fact.school_finance.c07 IS 'State revenue - Bilingual education programs'",
    "COMMENT ON COLUMN fact.school_finance.c08 IS 'State revenue - Gifted and talented programs'",
    "COMMENT ON COLUMN fact.school_finance.c09 IS 'State revenue - Career and technical education programs'",
    "COMMENT ON COLUMN fact.school_finance.c10 IS 'State revenue - School meal programs'",
    "COMMENT ON COLUMN fact.school_finance.c11 IS 'State revenue - Capital outlay and debt service programs'",
    "COMMENT ON COLUMN fact.school_finance.c12 IS 'State revenue - Transportation programs'",
    "COMMENT ON COLUMN fact.school_finance.c13 IS 'State revenue - All other revenues from state sources'",
    "COMMENT ON COLUMN fact.school_finance.c24 IS 'Census state, NCES local revenue'",
    "COMMENT ON COLUMN fact.school_finance.c35 IS 'State revenue - Nonspecified'",
    "COMMENT ON COLUMN fact.school_finance.c38 IS 'State payments on behalf - Benefits'",
    "COMMENT ON COLUMN fact.school_finance.c39 IS 'State payments on behalf - Nonbenefits'",
    "COMMENT ON COLUMN fact.school_finance.tlocrev IS 'Total revenue from local sources'",
    "COMMENT ON COLUMN fact.school_finance.t02 IS 'Local revenue - Parent government contributions'",
    "COMMENT ON COLUMN fact.school_finance.t06 IS 'Local revenue - Property taxes'",
    "COMMENT ON COLUMN fact.school_finance.t09 IS 'Local revenue - General sales or gross receipts taxes'",
    "COMMENT ON COLUMN fact.school_finance.t15 IS 'Local revenue - Public utility taxes'",
    "COMMENT ON COLUMN fact.school_finance.t40 IS 'Local revenue - Individual and corporate income taxes'",
    "COMMENT ON COLUMN fact.school_finance.t99 IS 'Local revenue - All other taxes'",
    "COMMENT ON COLUMN fact.school_finance.d11 IS 'Local revenue - Revenue from other school systems'",
    "COMMENT ON COLUMN fact.school_finance.d23 IS 'Local revenue - Revenue from cities and counties'",
    "COMMENT ON COLUMN fact.school_finance.a07 IS 'Local revenue - Tuition fees from pupils, parents, and other private sources'",
    "COMMENT ON COLUMN fact.school_finance.a08 IS 'Local revenue - Transportation fees from pupils, parents, and other private sources'",
    "COMMENT ON COLUMN fact.school_finance.a09 IS 'Local revenue - School meal programs'",
    "COMMENT ON COLUMN fact.school_finance.a11 IS 'Local revenue - Textbook sales and rentals'",
    "COMMENT ON COLUMN fact.school_finance.a13 IS 'Local revenue - District activity receipts'",
    "COMMENT ON COLUMN fact.school_finance.a15 IS 'Local revenue - Student fees, nonspecified'",
    "COMMENT ON COLUMN fact.school_finance.a20 IS 'Local revenue - Other sales and service revenues'",
    "COMMENT ON COLUMN fact.school_finance.a40 IS 'Local revenue - Rents and royalties'",
    "COMMENT ON COLUMN fact.school_finance.u11 IS 'Local revenue - Sale of property'",
    "COMMENT ON COLUMN fact.school_finance.u22 IS 'Local revenue - Interest earnings'",
    "COMMENT ON COLUMN fact.school_finance.u30 IS 'Local revenue - Fines and forfeits'",
    "COMMENT ON COLUMN fact.school_finance.u50 IS 'Local revenue - Private contributions'",
    "COMMENT ON COLUMN fact.school_finance.u97 IS 'Local revenue - Miscellaneous other local revenues'",
    "COMMENT ON COLUMN fact.school_finance.totalexp IS 'Total elementary-secondary expenditure'",
    "COMMENT ON COLUMN fact.school_finance.tcurelsc IS 'Total current spending for elementary-secondary programs'",
    "COMMENT ON COLUMN fact.school_finance.tcurinst IS 'Total current spending for instruction'",
    "COMMENT ON COLUMN fact.school_finance.e13 IS 'Current operation expenditure - Instruction'",
    "COMMENT ON COLUMN fact.school_finance.j13 IS 'State payments on behalf - Instruction benefits'",
    "COMMENT ON COLUMN fact.school_finance.j12 IS 'Own retirement system transfer - Instruction'",
    "COMMENT ON COLUMN fact.school_finance.j14 IS 'State payments on behalf - Instruction nonbenefits'",
    "COMMENT ON COLUMN fact.school_finance.v91 IS 'Exhibit - Payments to private schools'",
    "COMMENT ON COLUMN fact.school_finance.v92 IS 'Exhibit - Payments to charter schools'",
    "COMMENT ON COLUMN fact.school_finance.tcurssvc IS 'Total current spending for support services'",
    "COMMENT ON COLUMN fact.school_finance.e17 IS 'Current operation expenditure - Student support'",
    "COMMENT ON COLUMN fact.school_finance.e07 IS 'Current operation expenditure - Instructional staff support'",
    "COMMENT ON COLUMN fact.school_finance.e08 IS 'Current operation expenditure - General administration'",
    "COMMENT ON COLUMN fact.school_finance.e09 IS 'Current operation expenditure - School administration'",
    "COMMENT ON COLUMN fact.school_finance.v40 IS 'Current operation expenditure - Operation and maintenance of plant'",
    "COMMENT ON COLUMN fact.school_finance.v45 IS 'Current operation expenditure - Student transportation'",
    "COMMENT ON COLUMN fact.school_finance.v90 IS 'Current operation expenditure - Business/central/other support services'",
    "COMMENT ON COLUMN fact.school_finance.v85 IS 'Current operation expenditure - Nonspecified support services'",
    "COMMENT ON COLUMN fact.school_finance.j17 IS 'State payments on behalf - Student support benefits'",
    "COMMENT ON COLUMN fact.school_finance.j07 IS 'State payments on behalf - Instructional staff support benefits'",
    "COMMENT ON COLUMN fact.school_finance.j08 IS 'State payments on behalf - General administration benefits'",
    "COMMENT ON COLUMN fact.school_finance.j09 IS 'State payments on behalf - School administration benefits'",
    "COMMENT ON COLUMN fact.school_finance.j40 IS 'State payments on behalf - Operation and maintenance of plant benefits'",
    "COMMENT ON COLUMN fact.school_finance.j45 IS 'State payments on behalf - Student transportation benefits'",
    "COMMENT ON COLUMN fact.school_finance.j90 IS 'State payments on behalf - Business/central/other support services benefits'",
    "COMMENT ON COLUMN fact.school_finance.j11 IS 'Own retirement system transfer - Support services'",
    "COMMENT ON COLUMN fact.school_finance.j96 IS 'State payments on behalf - Support services, nonbenefits'",
    "COMMENT ON COLUMN fact.school_finance.tcuroth IS 'Total current spending for other elementary-secondary programs'",
    "COMMENT ON COLUMN fact.school_finance.e11 IS 'Current operation expenditure - Food services'",
    "COMMENT ON COLUMN fact.school_finance.v60 IS 'Current operation expenditure - Enterprise operations'",
    "COMMENT ON COLUMN fact.school_finance.v65 IS 'Current operation expenditure - Other elementary-secondary programs'",
    "COMMENT ON COLUMN fact.school_finance.j10 IS 'State payments on behalf - Other benefits'",
    "COMMENT ON COLUMN fact.school_finance.j97 IS 'State payments on behalf - Noninstructional and nonbenefits'",
    "COMMENT ON COLUMN fact.school_finance.nonelsec IS 'Total current spending for nonelementary-secondary programs'",
    "COMMENT ON COLUMN fact.school_finance.v70 IS 'Current operation expenditure - Community services'",
    "COMMENT ON COLUMN fact.school_finance.v75 IS 'Current operation expenditure - Adult education'",
    "COMMENT ON COLUMN fact.school_finance.v80 IS 'Current operation expenditure - Other nonelementary-secondary programs'",
    "COMMENT ON COLUMN fact.school_finance.j98 IS 'State payments on behalf - Nonelementary-secondary programs'",
    "COMMENT ON COLUMN fact.school_finance.tcapout IS 'Total capital outlay expenditure'",
    "COMMENT ON COLUMN fact.school_finance.f12 IS 'Capital outlay - Construction'",
    "COMMENT ON COLUMN fact.school_finance.g15 IS 'Capital outlay - Purchase of land and existing structures'",
    "COMMENT ON COLUMN fact.school_finance.k09 IS 'Capital outlay - Instructional equipment'",
    "COMMENT ON COLUMN fact.school_finance.k10 IS 'Capital outlay - Other equipment'",
    "COMMENT ON COLUMN fact.school_finance.k11 IS 'Capital outlay - Nonspecified equipment'",
    "COMMENT ON COLUMN fact.school_finance.j99 IS 'State payments on behalf - Capital outlay'",
    "COMMENT ON COLUMN fact.school_finance.l12 IS 'Payments to state governments'",
    "COMMENT ON COLUMN fact.school_finance.m12 IS 'Payments to local governments'",
    "COMMENT ON COLUMN fact.school_finance.q11 IS 'Payments to other school systems'",
    "COMMENT ON COLUMN fact.school_finance.i86 IS 'Interest on school system debt'",
    "COMMENT ON COLUMN fact.school_finance.z32 IS 'Total salaries and wages'",
    "COMMENT ON COLUMN fact.school_finance.z33 IS 'Total salaries and wages - Instruction'",
    "COMMENT ON COLUMN fact.school_finance.v11 IS 'Total salaries and wages - Student support'",
    "COMMENT ON COLUMN fact.school_finance.v13 IS 'Total salaries and wages - Instructional staff support'",
    "COMMENT ON COLUMN fact.school_finance.v15 IS 'Total salaries and wages - General administration'",
    "COMMENT ON COLUMN fact.school_finance.v17 IS 'Total salaries and wages - School administration'",
    "COMMENT ON COLUMN fact.school_finance.v21 IS 'Total salaries and wages - Operation and maintenance of plant'",
    "COMMENT ON COLUMN fact.school_finance.v23 IS 'Total salaries and wages - Student transportation'",
    "COMMENT ON COLUMN fact.school_finance.v37 IS 'Total salaries and wages - Business/central/other support services'",
    "COMMENT ON COLUMN fact.school_finance.v29 IS 'Total salaries and wages - Food services'",
    "COMMENT ON COLUMN fact.school_finance.z34 IS 'Total employee benefit payments'",
    "COMMENT ON COLUMN fact.school_finance.v10 IS 'Total employee benefit payments - Instruction'",
    "COMMENT ON COLUMN fact.school_finance.v12 IS 'Total employee benefit payments - Student support'",
    "COMMENT ON COLUMN fact.school_finance.v14 IS 'Total employee benefit payments - Instructional staff'",
    "COMMENT ON COLUMN fact.school_finance.v16 IS 'Total employee benefit payments - General administration'",
    "COMMENT ON COLUMN fact.school_finance.v18 IS 'Total employee benefit payments - School administration'",
    "COMMENT ON COLUMN fact.school_finance.v22 IS 'Total employee benefit payments - Operation and maintenance of plant'",
    "COMMENT ON COLUMN fact.school_finance.v24 IS 'Total employee benefit payments - Student transportation'",
    "COMMENT ON COLUMN fact.school_finance.v38 IS 'Total employee benefit payments - Business/central/other support services'",
    "COMMENT ON COLUMN fact.school_finance.v30 IS 'Total employee benefit payments - Food services'",
    "COMMENT ON COLUMN fact.school_finance.v32 IS 'Total employee benefit payments - Enterprise operations'",
    "COMMENT ON COLUMN fact.school_finance._19h IS 'Long-term debt outstanding at beginning of the fiscal year'",
    "COMMENT ON COLUMN fact.school_finance._21f IS 'Long-term debt issued during the fiscal year'",
    "COMMENT ON COLUMN fact.school_finance._31f IS 'Long-term debt retired during the fiscal year'",
    "COMMENT ON COLUMN fact.school_finance._41f IS 'Long-term debt outstanding at end of fiscal year'",
    "COMMENT ON COLUMN fact.school_finance._61v IS 'Short-term debt outstanding at beginning of the fiscal year'",
    "COMMENT ON COLUMN fact.school_finance._66v IS 'Short-term debt outstanding at end of the fiscal year'",
    "COMMENT ON COLUMN fact.school_finance.w01 IS 'Cash and deposits, held at end of fiscal year - Debt service funds'",
    "COMMENT ON COLUMN fact.school_finance.w31 IS 'Cash and deposits, held at end of fiscal year - Bond funds'",
    "COMMENT ON COLUMN fact.school_finance.w61 IS 'Cash and deposits, held at end of fiscal year - Other funds'",
    "COMMENT ON COLUMN fact.school_finance.ar1 IS 'COVID-19 Federal Assistance Funds - Revenue - CARES Act Elementary and Secondary School Emergency Relief (ESSER I) Fund'",
    "COMMENT ON COLUMN fact.school_finance.ar1a IS 'COVID-19 Federal Assistance Funds - Revenue - CRRSA Elementary and Secondary School Emergency Relief (ESSER II) Fund'",
    "COMMENT ON COLUMN fact.school_finance.ar1b IS 'COVID-19 Federal Assistance Funds - Revenue - ARP Act Elementary and Secondary School Emergency Relief (ARP ESSER) Fund'",
    "COMMENT ON COLUMN fact.school_finance.ar2 IS 'COVID-19 Federal Assistance Funds - Revenue - CARES Act Governor''s Emergency Education Relief (GEER I) Fund'",
    "COMMENT ON COLUMN fact.school_finance.ar2a IS 'COVID-19 Federal Assistance Funds - Revenue - CRRSA Act Governor''s Emergency Education Relief (GEER II) Fund'",
    "COMMENT ON COLUMN fact.school_finance.ar3 IS 'COVID-19 Federal Assistance Funds - Revenue - Education Stabilization Fund - Reimagine Workforce Preparation (ESF-RWP) Discretionary Grant'",
    "COMMENT ON COLUMN fact.school_finance.ar6 IS 'COVID-19 Federal Assistance Funds - Revenue - Coronavirus Relief Fund (CRF)'",
    "COMMENT ON COLUMN fact.school_finance.ar6a IS 'COVID-19 Federal Assistance Funds - Revenue - ARP Act Coronavirus State and Local Fiscal Recovery Funds (SLFRF)'",
    "COMMENT ON COLUMN fact.school_finance.ae1 IS 'COVID-19 Federal Assistance Funds - Expenditure - Current spending'",
    "COMMENT ON COLUMN fact.school_finance.ae1a IS 'COVID-19 Federal Assistance Funds - Expenditure - Current spending from ESSER I Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae1b IS 'COVID-19 Federal Assistance Funds - Expenditure - Current spending from ESSER II Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae1c IS 'COVID-19 Federal Assistance Funds - Expenditure - Current spending from ARP ESSER Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae1d IS 'COVID-19 Federal Assistance Funds - Expenditure - Current spending from GEER I Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae1e IS 'COVID-19 Federal Assistance Funds - Expenditure - Current spending from GEER II Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae1f IS 'COVID-19 Federal Assistance Funds - Expenditure - Current spending from CRF'",
    "COMMENT ON COLUMN fact.school_finance.ae1g IS 'COVID-19 Federal Assistance Funds - Expenditure - Current spending from SLFRF'",
    "COMMENT ON COLUMN fact.school_finance.ae2 IS 'COVID-19 Federal Assistance Funds - Expenditure - Instructional'",
    "COMMENT ON COLUMN fact.school_finance.ae2a IS 'COVID-19 Federal Assistance Funds - Expenditure - Instructional spending from ESSER I Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae2b IS 'COVID-19 Federal Assistance Funds - Expenditure - Instructional spending from ESSER II Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae2c IS 'COVID-19 Federal Assistance Funds - Expenditure - Instructional spending from ARP ESSER Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae2d IS 'COVID-19 Federal Assistance Funds - Expenditure - Instructional spending from GEER I Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae2e IS 'COVID-19 Federal Assistance Funds - Expenditure - Instructional spending from GEER II Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae2f IS 'COVID-19 Federal Assistance Funds - Expenditure - Instructional spending from CRF'",
    "COMMENT ON COLUMN fact.school_finance.ae2g IS 'COVID-19 Federal Assistance Funds - Expenditure - Instructional spending from SLFRF'",
    "COMMENT ON COLUMN fact.school_finance.ae3 IS 'COVID-19 Federal Assistance Funds - Expenditure - Support services'",
    "COMMENT ON COLUMN fact.school_finance.ae4 IS 'COVID-19 Federal Assistance Funds - Expenditure - Capital outlay'",
    "COMMENT ON COLUMN fact.school_finance.ae4a IS 'COVID-19 Federal Assistance Funds - Expenditure - Capital outlay spending from ESSER I Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae4b IS 'COVID-19 Federal Assistance Funds - Expenditure - Capital outlay spending from ESSER II Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae4c IS 'COVID-19 Federal Assistance Funds - Expenditure - Capital outlay spending from ARP ESSER Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae4d IS 'COVID-19 Federal Assistance Funds - Expenditure - Capital outlay spending from GEER I Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae4e IS 'COVID-19 Federal Assistance Funds - Expenditure - Capital outlay spending from GEER II Funds'",
    "COMMENT ON COLUMN fact.school_finance.ae4f IS 'COVID-19 Federal Assistance Funds - Expenditure - Capital outlay spending from CRF'",
    "COMMENT ON COLUMN fact.school_finance.ae4g IS 'COVID-19 Federal Assistance Funds - Expenditure - Capital outlay spending from SLFRF'",
    "COMMENT ON COLUMN fact.school_finance.ae5 IS 'COVID-19 Federal Assistance Funds - Expenditure - Technology-related supplies and purchased services'",
    "COMMENT ON COLUMN fact.school_finance.ae6 IS 'COVID-19 Federal Assistance Funds - Expenditure - Technology-related equipment'",
    "COMMENT ON COLUMN fact.school_finance.ae7 IS 'COVID-19 Federal Assistance Funds - Expenditure - Operation and maintenance of plant'",
    "COMMENT ON COLUMN fact.school_finance.ae8 IS 'COVID-19 Federal Assistance Funds - Expenditure - Food services'",
    "COMMENT ON COLUMN fact.school_finance.ar4 IS 'COVID-19 Federal Assistance Funds - Revenue - Education Stabilization Fund - Rethink K-12 Education Models (ESF-REM) Discretionary Grant'",
    "COMMENT ON COLUMN fact.school_finance.ar5 IS 'COVID-19 Federal Assistance Funds - Revenue - Project School Emergency Response to Violence (Project SERV)'",
    "COMMENT ON COLUMN fact.school_finance.c16 IS 'Federal revenue through the state - Math, science, and teacher quality'",
    "COMMENT ON COLUMN fact.school_finance.c17 IS 'Federal revenue through the state - Safe and drug-free schools'",
    "COMMENT ON COLUMN fact.school_finance.c18 IS 'Federal revenue through the state - Title V, Part A'",
    "COMMENT ON COLUMN fact.school_finance.j85 IS 'State payments on behalf - Nonspecified benefits'",
    "COMMENT ON COLUMN fact.school_finance.v35 IS 'Current operation expenditure - Business support services'",
    "COMMENT ON COLUMN fact.school_finance.v50 IS 'Current operation expenditure - Central support services'",
    "COMMENT ON COLUMN fact.school_finance.v55 IS 'Current operation expenditure - Other support services'",
    "COMMENT ON COLUMN fact.school_finance.j15 IS 'State payments on behalf - Support services'",
    "COMMENT ON COLUMN fact.school_finance.v19 IS 'Total salaries and wages - Business support services'",
    "COMMENT ON COLUMN fact.school_finance.v25 IS 'Total salaries and wages - Central support services'",
    "COMMENT ON COLUMN fact.school_finance.v27 IS 'Total salaries and wages - All other support services'",
    "COMMENT ON COLUMN fact.school_finance.v20 IS 'Total employee benefit payments - Business support services'",
    "COMMENT ON COLUMN fact.school_finance.v26 IS 'Total employee benefit payments - Central support services'",
    "COMMENT ON COLUMN fact.school_finance.v28 IS 'Total employee benefit payments - All other support services'",
)


def upgrade() -> None:
    """Create the tables, empty."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the published files stay."""
    op.execute("DROP TABLE IF EXISTS fact.school_finance_flag")
    op.execute("DROP TABLE IF EXISTS fact.school_finance")
