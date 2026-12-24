"""Published national statistics for places: poverty, health insurance, building permits, house prices, regional accounts.

Revision ID: e2f7a9d4c813
Revises: c6d8f1a3e540
"""

from __future__ import annotations

from alembic import op

revision = "e2f7a9d4c813"
down_revision = "c6d8f1a3e540"
branch_labels = None
depends_on = None

TABLES = (
    "regional_economy", "regional_economy_line", "house_price_period", "house_price_year", "building_permit",
    "health_insurance_estimate", "poverty_school_district", "poverty_estimate", "statistics_file",
)

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.statistics_file (
        file_no INTEGER GENERATED ALWAYS AS IDENTITY, product TEXT NOT NULL, release_year SMALLINT NOT NULL, source_artifact_id UUID NOT NULL,
        member TEXT NOT NULL, row_count INTEGER NOT NULL, loaded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, PRIMARY KEY (file_no),
        UNIQUE (product, release_year, source_artifact_id, member), FOREIGN KEY(source_artifact_id) REFERENCES ingest.artifact (artifact_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.poverty_estimate (
        file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL, state_fips TEXT NOT NULL, county_fips TEXT NOT NULL,
        name TEXT NOT NULL, postal TEXT, poor INTEGER, poor_low INTEGER, poor_high INTEGER, poor_pct NUMERIC(4, 1), poor_pct_low NUMERIC(4, 1),
        poor_pct_high NUMERIC(4, 1), poor_0_17 INTEGER, poor_0_17_low INTEGER, poor_0_17_high INTEGER, poor_0_17_pct NUMERIC(4, 1),
        poor_0_17_pct_low NUMERIC(4, 1), poor_0_17_pct_high NUMERIC(4, 1), poor_5_17_in_families INTEGER, poor_5_17_in_families_low INTEGER,
        poor_5_17_in_families_high INTEGER, poor_5_17_in_families_pct NUMERIC(4, 1), poor_5_17_in_families_pct_low NUMERIC(4, 1),
        poor_5_17_in_families_pct_high NUMERIC(4, 1), median_income INTEGER, median_income_low INTEGER, median_income_high INTEGER, poor_0_4 INTEGER,
        poor_0_4_low INTEGER, poor_0_4_high INTEGER, poor_0_4_pct NUMERIC(4, 1), poor_0_4_pct_low NUMERIC(4, 1), poor_0_4_pct_high NUMERIC(4, 1),
        PRIMARY KEY (year, state_fips, county_fips), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS poverty_estimate_file_idx ON fact.poverty_estimate USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.poverty_school_district (
        file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL, state_fips TEXT NOT NULL, district_id TEXT NOT NULL,
        name TEXT NOT NULL, population INTEGER, children_5_17 INTEGER, poor_children_5_17 INTEGER, PRIMARY KEY (year, state_fips, district_id),
        FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS poverty_school_district_file_idx ON fact.poverty_school_district USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.health_insurance_estimate (
        file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL, version TEXT NOT NULL, state_fips TEXT NOT NULL,
        county_fips TEXT NOT NULL, agecat SMALLINT NOT NULL, racecat SMALLINT NOT NULL, sexcat SMALLINT NOT NULL, iprcat SMALLINT NOT NULL, people_all_incomes INTEGER, people INTEGER,
        people_moe INTEGER, uninsured INTEGER, uninsured_moe INTEGER, insured INTEGER, insured_moe INTEGER, uninsured_pct NUMERIC(4, 1),
        uninsured_pct_moe NUMERIC(4, 1), insured_pct NUMERIC(4, 1), insured_pct_moe NUMERIC(4, 1), uninsured_pct_all_incomes NUMERIC(4, 1),
        uninsured_pct_all_incomes_moe NUMERIC(4, 1), insured_pct_all_incomes NUMERIC(4, 1), insured_pct_all_incomes_moe NUMERIC(4, 1),
        PRIMARY KEY (year, state_fips, county_fips, agecat, racecat, sexcat, iprcat, version),
        FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS health_insurance_estimate_file_idx ON fact.health_insurance_estimate USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.building_permit (
        file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL, level TEXT NOT NULL, state_fips TEXT NOT NULL,
        county_fips TEXT NOT NULL, permit_office_id TEXT NOT NULL, name TEXT NOT NULL, region TEXT, division TEXT, census_place TEXT, fips_place TEXT,
        fips_mcd TEXT, msa_or_cmsa TEXT, pmsa TEXT, csa TEXT, cbsa TEXT, footnote TEXT, central_city TEXT, zip_code TEXT, place_population INTEGER,
        months_reported SMALLINT, months_reported_second SMALLINT, one_unit_buildings BIGINT, one_unit_homes BIGINT, one_unit_value BIGINT,
        two_units_buildings BIGINT, two_units_homes BIGINT, two_units_value BIGINT, three_four_units_buildings BIGINT, three_four_units_homes BIGINT,
        three_four_units_value BIGINT, five_plus_units_buildings BIGINT, five_plus_units_homes BIGINT, five_plus_units_value BIGINT,
        one_unit_buildings_reported BIGINT, one_unit_homes_reported BIGINT, one_unit_value_reported BIGINT, two_units_buildings_reported BIGINT,
        two_units_homes_reported BIGINT, two_units_value_reported BIGINT, three_four_units_buildings_reported BIGINT,
        three_four_units_homes_reported BIGINT, three_four_units_value_reported BIGINT, five_plus_units_buildings_reported BIGINT,
        five_plus_units_homes_reported BIGINT, five_plus_units_value_reported BIGINT, PRIMARY KEY (level, year, state_fips, county_fips, permit_office_id),
        CONSTRAINT building_permit_level_check CHECK (level IN ('state', 'county', 'place')),
        FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS building_permit_file_idx ON fact.building_permit USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.house_price_year (
        file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, level TEXT NOT NULL, area_code TEXT NOT NULL, year SMALLINT NOT NULL, name TEXT,
        state TEXT, change_pct NUMERIC(7, 2), hpi NUMERIC(9, 2), hpi_1990 NUMERIC(9, 2), hpi_2000 NUMERIC(9, 2), PRIMARY KEY (level, area_code, year),
        FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS house_price_year_file_idx ON fact.house_price_year USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.house_price_period (
        file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, hpi_type TEXT NOT NULL, hpi_flavor TEXT NOT NULL, frequency TEXT NOT NULL,
        level TEXT NOT NULL, area_code TEXT NOT NULL, year SMALLINT NOT NULL, period SMALLINT NOT NULL, name TEXT NOT NULL, index_nsa NUMERIC(9, 2),
        index_sa NUMERIC(9, 2), standard_error NUMERIC(9, 2), note TEXT, PRIMARY KEY (area_code, hpi_type, hpi_flavor, frequency, year, period, level),
        FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS house_price_period_file_idx ON fact.house_price_period USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.regional_economy_line (
        file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, table_name TEXT NOT NULL, line_code INTEGER NOT NULL, industry_code TEXT,
        description TEXT NOT NULL, unit TEXT NOT NULL, PRIMARY KEY (table_name, line_code), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS regional_economy_line_file_idx ON fact.regional_economy_line USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.regional_economy (
        file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, table_name TEXT NOT NULL, line_code INTEGER NOT NULL, geo_fips TEXT NOT NULL,
        geo_name TEXT NOT NULL, region TEXT, first_year SMALLINT NOT NULL, values NUMERIC[] NOT NULL, notes TEXT[],
        PRIMARY KEY (geo_fips, table_name, line_code),
        CONSTRAINT regional_economy_notes_check CHECK (notes IS NULL OR cardinality(notes) = cardinality("values")),
        FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS regional_economy_file_idx ON fact.regional_economy USING brin (file_no)
    """,
    """
    CREATE OR REPLACE VIEW fact.regional_economy_value AS
    SELECT e.table_name, e.line_code, l.description, l.unit, e.geo_fips, e.geo_name, (e.first_year + v.place - 1)::smallint AS year, v.value, e.notes[v.place] AS note
    FROM fact.regional_economy e JOIN fact.regional_economy_line l USING (table_name, line_code)
    CROSS JOIN LATERAL unnest(e."values") WITH ORDINALITY AS v(value, place)
    """,
)


def upgrade() -> None:
    """Create the tables, empty."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Drop them; `load-statistics` rebuilds every row from the kept files."""
    op.execute("DROP VIEW IF EXISTS fact.regional_economy_value")
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
