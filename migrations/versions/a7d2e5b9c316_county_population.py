"""County population by age, sex, race and Hispanic origin since 2000.

Revision ID: a7d2e5b9c316
Revises: f4b1c8e6a927
"""

from __future__ import annotations

from alembic import op

revision = "a7d2e5b9c316"
down_revision = "f4b1c8e6a927"
branch_labels = None
depends_on = None

TABLES = ("county_population_age_sex", "county_population_single_age", "county_population_group")

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.county_population_group (file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, series_end SMALLINT NOT
    NULL, state_fips TEXT NOT NULL, county_fips TEXT NOT NULL, estimate_date DATE NOT NULL, estimate_kind TEXT NOT NULL, age_group SMALLINT NOT
    NULL, age_from SMALLINT, age_to SMALLINT, name TEXT NOT NULL, tot_pop INTEGER, tot_male INTEGER, tot_female INTEGER, wa_male INTEGER,
    wa_female INTEGER, ba_male INTEGER, ba_female INTEGER, ia_male INTEGER, ia_female INTEGER, aa_male INTEGER, aa_female INTEGER, na_male
    INTEGER, na_female INTEGER, tom_male INTEGER, tom_female INTEGER, wac_male INTEGER, wac_female INTEGER, bac_male INTEGER, bac_female
    INTEGER, iac_male INTEGER, iac_female INTEGER, aac_male INTEGER, aac_female INTEGER, nac_male INTEGER, nac_female INTEGER, nh_male INTEGER,
    nh_female INTEGER, nhwa_male INTEGER, nhwa_female INTEGER, nhba_male INTEGER, nhba_female INTEGER, nhia_male INTEGER, nhia_female INTEGER,
    nhaa_male INTEGER, nhaa_female INTEGER, nhna_male INTEGER, nhna_female INTEGER, nhtom_male INTEGER, nhtom_female INTEGER, nhwac_male
    INTEGER, nhwac_female INTEGER, nhbac_male INTEGER, nhbac_female INTEGER, nhiac_male INTEGER, nhiac_female INTEGER, nhaac_male INTEGER,
    nhaac_female INTEGER, nhnac_male INTEGER, nhnac_female INTEGER, h_male INTEGER, h_female INTEGER, hwa_male INTEGER, hwa_female INTEGER,
    hba_male INTEGER, hba_female INTEGER, hia_male INTEGER, hia_female INTEGER, haa_male INTEGER, haa_female INTEGER, hna_male INTEGER,
    hna_female INTEGER, htom_male INTEGER, htom_female INTEGER, hwac_male INTEGER, hwac_female INTEGER, hbac_male INTEGER, hbac_female INTEGER,
    hiac_male INTEGER, hiac_female INTEGER, haac_male INTEGER, haac_female INTEGER, hnac_male INTEGER, hnac_female INTEGER, PRIMARY KEY
    (series_end, state_fips, county_fips, estimate_date, estimate_kind, age_group), FOREIGN KEY(file_no) REFERENCES fact.statistics_file
    (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS county_population_group_file_idx ON fact.county_population_group USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.county_population_single_age (file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, series_end SMALLINT
    NOT NULL, state_fips TEXT NOT NULL, county_fips TEXT NOT NULL, estimate_date DATE NOT NULL, estimate_kind TEXT NOT NULL, age SMALLINT NOT
    NULL, name TEXT NOT NULL, tot_pop INTEGER, tot_male INTEGER, tot_female INTEGER, PRIMARY KEY (series_end, state_fips, county_fips,
    estimate_date, estimate_kind, age), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS county_population_single_age_file_idx ON fact.county_population_single_age USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.county_population_age_sex (file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, series_end SMALLINT NOT
    NULL, state_fips TEXT NOT NULL, county_fips TEXT NOT NULL, estimate_date DATE NOT NULL, estimate_kind TEXT NOT NULL, name TEXT NOT NULL,
    popestimate INTEGER, popest_male INTEGER, popest_fem INTEGER, under5_tot INTEGER, under5_male INTEGER, under5_fem INTEGER, age513_tot
    INTEGER, age513_male INTEGER, age513_fem INTEGER, age1417_tot INTEGER, age1417_male INTEGER, age1417_fem INTEGER, age1824_tot INTEGER,
    age1824_male INTEGER, age1824_fem INTEGER, age16plus_tot INTEGER, age16plus_male INTEGER, age16plus_fem INTEGER, age18plus_tot INTEGER,
    age18plus_male INTEGER, age18plus_fem INTEGER, age1544_tot INTEGER, age1544_male INTEGER, age1544_fem INTEGER, age2544_tot INTEGER,
    age2544_male INTEGER, age2544_fem INTEGER, age4564_tot INTEGER, age4564_male INTEGER, age4564_fem INTEGER, age65plus_tot INTEGER,
    age65plus_male INTEGER, age65plus_fem INTEGER, age04_tot INTEGER, age04_male INTEGER, age04_fem INTEGER, age59_tot INTEGER, age59_male
    INTEGER, age59_fem INTEGER, age1014_tot INTEGER, age1014_male INTEGER, age1014_fem INTEGER, age1519_tot INTEGER, age1519_male INTEGER,
    age1519_fem INTEGER, age2024_tot INTEGER, age2024_male INTEGER, age2024_fem INTEGER, age2529_tot INTEGER, age2529_male INTEGER, age2529_fem
    INTEGER, age3034_tot INTEGER, age3034_male INTEGER, age3034_fem INTEGER, age3539_tot INTEGER, age3539_male INTEGER, age3539_fem INTEGER,
    age4044_tot INTEGER, age4044_male INTEGER, age4044_fem INTEGER, age4549_tot INTEGER, age4549_male INTEGER, age4549_fem INTEGER, age5054_tot
    INTEGER, age5054_male INTEGER, age5054_fem INTEGER, age5559_tot INTEGER, age5559_male INTEGER, age5559_fem INTEGER, age6064_tot INTEGER,
    age6064_male INTEGER, age6064_fem INTEGER, age6569_tot INTEGER, age6569_male INTEGER, age6569_fem INTEGER, age7074_tot INTEGER, age7074_male
    INTEGER, age7074_fem INTEGER, age7579_tot INTEGER, age7579_male INTEGER, age7579_fem INTEGER, age8084_tot INTEGER, age8084_male INTEGER,
    age8084_fem INTEGER, age85plus_tot INTEGER, age85plus_male INTEGER, age85plus_fem INTEGER, median_age_tot NUMERIC(4, 1), median_age_male
    NUMERIC(4, 1), median_age_fem NUMERIC(4, 1), PRIMARY KEY (series_end, state_fips, county_fips, estimate_date, estimate_kind), FOREIGN
    KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS county_population_age_sex_file_idx ON fact.county_population_age_sex USING brin (file_no)
    """,
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
