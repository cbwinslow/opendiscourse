"""Published national statistics for places, one typed table per kind of file.

Every row carries ``file_no``, which names its published file in ``fact.statistics_file``, and its line there.
``ingestion.national_statistics`` loads them. Codes stay text because their leading zeros count.
"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

from ..ingestion.county_income import columns as income_columns
from ..ingestion.cps_voting import TEXT_COLUMNS, layout
from ..ingestion.finance_history import columns as history_columns
from ..ingestion.medicaid_new_adults import DOLLAR_COLUMNS, NATION, PEOPLE_COLUMNS
from ..ingestion.school_finance import columns as school_columns
from ..ingestion.school_finance_early import columns as early_school_columns

fact_statistics_file = Table(
    "statistics_file",
    SQLModel.metadata,
    Column("file_no", Integer, Identity(always=True), primary_key=True),
    Column("product", Text, nullable=False),
    Column("release_year", SmallInteger, nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("member", Text, nullable=False),
    Column("row_count", Integer, nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    UniqueConstraint("product", "release_year", "source_artifact_id", "member"),
    schema="fact",
)


def _statistics(name: str, *columns: Column | PrimaryKeyConstraint | CheckConstraint | Index) -> Table:
    """A table whose rows point at their published file; the small range index serves replacing a file."""
    return Table(
        name,
        SQLModel.metadata,
        Column("file_no", Integer, ForeignKey("fact.statistics_file.file_no"), nullable=False),
        Column("source_line", Integer, nullable=False),
        *columns,
        Index(f"{name}_file_idx", "file_no", postgresql_using="brin"),
        schema="fact",
    )


def _bounded(name: str, kind: type[BigInteger | Integer] | Numeric) -> list[Column]:
    return [Column(f"{name}{end}", kind) for end in ("", "_low", "_high")]


#: Census SAIPE: people in poverty and median income. ``county_fips`` is 000 for a state, and state 00 is the nation.
fact_poverty_estimate = _statistics(
    "poverty_estimate",
    Column("year", SmallInteger, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("county_fips", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("postal", Text),
    *_bounded("poor", Integer), *_bounded("poor_pct", Numeric(4, 1)),
    *_bounded("poor_0_17", Integer), *_bounded("poor_0_17_pct", Numeric(4, 1)),
    *_bounded("poor_5_17_in_families", Integer), *_bounded("poor_5_17_in_families_pct", Numeric(4, 1)),
    *_bounded("median_income", Integer),
    *_bounded("poor_0_4", Integer), *_bounded("poor_0_4_pct", Numeric(4, 1)),
    PrimaryKeyConstraint("year", "state_fips", "county_fips"),
)

#: Census SAIPE: school-age children in poverty by school district.
fact_poverty_school_district = _statistics(
    "poverty_school_district",
    Column("year", SmallInteger, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("district_id", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("population", Integer),
    Column("children_5_17", Integer),
    Column("poor_children_5_17", Integer),
    PrimaryKeyConstraint("year", "state_fips", "district_id"),
)

#: Census SAHIE: people with and without health insurance. The four category codes are the publisher's.
#: ``people`` counts the income group; 2005 prints only ``people_all_incomes``, the whole group whatever its income.
fact_health_insurance_estimate = _statistics(
    "health_insurance_estimate",
    Column("year", SmallInteger, nullable=False),
    Column("version", Text, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("county_fips", Text, nullable=False),
    *(Column(name, SmallInteger, nullable=False) for name in ("agecat", "racecat", "sexcat", "iprcat")),
    Column("people_all_incomes", Integer),
    *(Column(name + end, Integer) for name in ("people", "uninsured", "insured") for end in ("", "_moe")),
    *(Column(name + end, Numeric(4, 1)) for name in ("uninsured_pct", "insured_pct", "uninsured_pct_all_incomes", "insured_pct_all_incomes") for end in ("", "_moe")),
    PrimaryKeyConstraint("year", "state_fips", "county_fips", "agecat", "racecat", "sexcat", "iprcat", "version"),
)

SIZES = ("one_unit", "two_units", "three_four_units", "five_plus_units")
#: Census building permits. ``level`` is state (values in thousands of dollars), county or place (dollars).
#: State files also hold totals, whose ``state_fips`` is R1-R4 for a region, D1-D9 for a division and US for the nation.
fact_building_permit = _statistics(
    "building_permit",
    Column("year", SmallInteger, nullable=False),
    Column("level", Text, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("county_fips", Text, nullable=False),
    Column("permit_office_id", Text, nullable=False),
    Column("name", Text, nullable=False),
    *(Column(name, Text) for name in ("region", "division", "census_place", "fips_place", "fips_mcd", "msa_or_cmsa", "pmsa", "csa", "cbsa", "footnote", "central_city", "zip_code")),
    Column("place_population", Integer),
    Column("months_reported", SmallInteger),
    Column("months_reported_second", SmallInteger),
    *(Column(f"{size}_{what}{end}", BigInteger) for end in ("", "_reported") for size in SIZES for what in ("buildings", "homes", "value")),
    PrimaryKeyConstraint("level", "year", "state_fips", "county_fips", "permit_office_id"),
    CheckConstraint("level IN ('state', 'county', 'place')", name="building_permit_level_check"),
)

#: FHFA yearly house price index for one area.
fact_house_price_year = _statistics(
    "house_price_year",
    Column("level", Text, nullable=False),
    Column("area_code", Text, nullable=False),
    Column("year", SmallInteger, nullable=False),
    Column("name", Text),
    Column("state", Text),
    Column("change_pct", Numeric(7, 2)),
    Column("hpi", Numeric(9, 2)),
    Column("hpi_1990", Numeric(9, 2)),
    Column("hpi_2000", Numeric(9, 2)),
    PrimaryKeyConstraint("level", "area_code", "year"),
)

#: FHFA monthly and quarterly indexes for large areas, with every published variant.
fact_house_price_period = _statistics(
    "house_price_period",
    *(Column(name, Text, nullable=False) for name in ("hpi_type", "hpi_flavor", "frequency", "level", "area_code")),
    Column("year", SmallInteger, nullable=False),
    Column("period", SmallInteger, nullable=False),
    Column("name", Text, nullable=False),
    Column("index_nsa", Numeric(9, 2)),
    Column("index_sa", Numeric(9, 2)),
    Column("standard_error", Numeric(9, 2)),
    Column("note", Text),
    PrimaryKeyConstraint("area_code", "hpi_type", "hpi_flavor", "frequency", "year", "period", "level"),
)

#: BEA regional accounts: what each line of each table measures.
fact_regional_economy_line = _statistics(
    "regional_economy_line",
    Column("table_name", Text, nullable=False),
    Column("line_code", Integer, nullable=False),
    Column("industry_code", Text),
    Column("description", Text, nullable=False),
    Column("unit", Text, nullable=False),
    PrimaryKeyConstraint("table_name", "line_code"),
)
#: BEA regional accounts: one line of one table for one area, a value per year from ``first_year``. ``notes`` holds the
#: publisher's mark, such as (D) for withheld, in the place of each missing value, and is NULL when none is missing.
fact_regional_economy = _statistics(
    "regional_economy",
    Column("table_name", Text, nullable=False),
    Column("line_code", Integer, nullable=False),
    Column("geo_fips", Text, nullable=False),
    Column("geo_name", Text, nullable=False),
    Column("region", Text),
    Column("first_year", SmallInteger, nullable=False),
    Column("values", ARRAY(Numeric), nullable=False),
    Column("notes", ARRAY(Text)),
    PrimaryKeyConstraint("geo_fips", "table_name", "line_code"),
    CheckConstraint("notes IS NULL OR cardinality(notes) = cardinality(\"values\")", name="regional_economy_notes_check"),
)

#: BEA national accounts and fixed assets: the printed tables. One table (FAAt210) has lines but no title in the publisher's list.
fact_national_account_table = _statistics(
    "national_account_table",
    Column("table_id", Text, nullable=False),
    Column("title", Text, nullable=False),
    PrimaryKeyConstraint("table_id"),
)
#: What a series measures. A value times 10 to the power of minus ``scale`` is in single dollars, persons or units; percentages and
#: indexes have scale 0. ``parents`` are the series it is part of, as printed; a few of those codes are not published themselves.
fact_national_account_series = _statistics(
    "national_account_series",
    Column("series_code", Text, nullable=False),
    Column("label", Text, nullable=False),
    Column("metric", Text, nullable=False),
    Column("calculation", Text, nullable=False),
    Column("scale", SmallInteger, nullable=False),
    Column("parents", ARRAY(Text)),
    PrimaryKeyConstraint("series_code"),
)
#: Where a series is printed. One series can be on many tables, and twice on one.
fact_national_account_line = _statistics(
    "national_account_line",
    Column("table_id", Text, nullable=False),
    Column("line_no", SmallInteger, nullable=False),
    Column("series_code", Text, nullable=False),
    PrimaryKeyConstraint("table_id", "line_no", "series_code"),
    Index("national_account_line_series_idx", "series_code"),
)
#: One value as printed, for the year (A), quarter (Q) or month (M) that starts on ``period_start``. Only the latest estimate is published.
fact_national_account_value = _statistics(
    "national_account_value",
    Column("series_code", Text, nullable=False),
    Column("frequency", Text, nullable=False),
    Column("period_start", Date, nullable=False),
    Column("value", Numeric, nullable=False),
    PrimaryKeyConstraint("series_code", "frequency", "period_start"),
    CheckConstraint("frequency IN ('A', 'Q', 'M')", name="national_account_value_frequency_check"),
)

#: Statistical releases of the Federal Reserve Board. A series belongs to one release; the same code in two releases is two rows, as published.
#: A value times ``multiplier`` is in single dollars, units or percent. ``description`` is set where it says more than ``title``.
fact_federal_reserve_series = _statistics(
    "federal_reserve_series",
    Column("release", Text, nullable=False),
    Column("series_code", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("description", Text),
    Column("frequency", Text, nullable=False),
    Column("unit", Text, nullable=False),
    Column("multiplier", Numeric, nullable=False),
    Column("currency", Text),
    PrimaryKeyConstraint("release", "series_code"),
)
#: The groups of a release a series is printed in; a few series are in two.
fact_federal_reserve_group = _statistics(
    "federal_reserve_group",
    Column("release", Text, nullable=False),
    Column("group_code", Text, nullable=False),
    Column("series_code", Text, nullable=False),
    Column("title", Text, nullable=False),
    PrimaryKeyConstraint("release", "group_code", "series_code"),
)
#: What sets a series apart in its release (maturity, holder, sector, adjustment, ...): the code and the publisher's words for it.
fact_federal_reserve_attribute = _statistics(
    "federal_reserve_attribute",
    Column("release", Text, nullable=False),
    Column("series_code", Text, nullable=False),
    Column("attribute", Text, nullable=False),
    Column("code", Text, nullable=False),
    Column("meaning", Text),
    PrimaryKeyConstraint("release", "series_code", "attribute"),
    Index("federal_reserve_attribute_code_idx", "release", "attribute", "code"),
)
#: One value as printed, for the day, or the period that ends on ``period_end``. Without a number ``status`` says why: ND no data,
#: NA not available, NC not calculable.
fact_federal_reserve_value = _statistics(
    "federal_reserve_value",
    Column("release", Text, nullable=False),
    Column("series_code", Text, nullable=False),
    Column("period_end", Date, nullable=False),
    Column("value", Numeric),
    Column("status", Text),
    PrimaryKeyConstraint("release", "series_code", "period_end"),
    CheckConstraint("(value IS NULL) = (status IS NOT NULL)", name="federal_reserve_value_status_check"),
)

#: Economic indicators of the Census Bureau. ``notes`` are the publisher's own, with their HTML; they say what the letters in ``status`` mean.
fact_economic_indicator_program = _statistics(
    "economic_indicator_program",
    Column("program", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("frequency", Text, nullable=False),
    Column("published_at", DateTime(timezone=True), nullable=False),
    Column("notes", Text),
    PrimaryKeyConstraint("program"),
    CheckConstraint("frequency IN ('month', 'quarter')", name="economic_indicator_program_frequency_check"),
)
#: What the codes of a program stand for. ``parent_code`` is the category this one is part of; ``state_fips`` is set for an area that is a state.
fact_economic_indicator_code = _statistics(
    "economic_indicator_code",
    Column("program", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("code", Text, nullable=False),
    Column("position", SmallInteger, nullable=False),
    Column("parent_code", Text),
    Column("title", Text, nullable=False),
    Column("unit", Text),
    Column("state_fips", Text),
    PrimaryKeyConstraint("program", "kind", "code"),
    CheckConstraint("kind IN ('category', 'measure', 'error', 'area')", name="economic_indicator_code_kind_check"),
)
#: One value as printed, for the month or quarter that starts on ``period_start``. ``measure_code`` is a figure or the sampling error of one.
#: Without a number ``status`` holds the publisher's letter for the reason.
fact_economic_indicator_value = _statistics(
    "economic_indicator_value",
    Column("program", Text, nullable=False),
    Column("category_code", Text, nullable=False),
    Column("measure_code", Text, nullable=False),
    Column("area_code", Text, nullable=False),
    Column("seasonally_adjusted", Boolean, nullable=False),
    Column("period_start", Date, nullable=False),
    Column("value", Numeric),
    Column("status", Text),
    PrimaryKeyConstraint("program", "category_code", "measure_code", "area_code", "seasonally_adjusted", "period_start"),
    CheckConstraint("(value IS NULL) = (status IS NOT NULL)", name="economic_indicator_value_status_check"),
)

#: State and local government finances. Amounts are thousands of dollars. ``government_id`` is the Census Bureau's own number:
#: 14 characters before 2017 (9 in 1992), 12 since, and the two kinds do not join. ``state_fips`` is translated for the years before 2017.
fact_government_finance_unit = _statistics(
    "government_finance_unit",
    Column("year", SmallInteger, nullable=False),
    Column("government_id", Text, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("government_type", SmallInteger, nullable=False),
    Column("name", Text, nullable=False),
    Column("county_name", Text),
    Column("county_fips", Text),
    Column("place_fips", Text),
    Column("population", Integer),
    Column("population_year", Text),
    Column("enrollment", Integer),
    Column("enrollment_year", Text),
    Column("district_function", Text),
    Column("school_level", Text),
    Column("fiscal_year_end", Text),
    Column("unexplained", Text),
    Column("printed_after_place", Text),
    PrimaryKeyConstraint("year", "government_id"),
)

fact_government_finance_item = _statistics(
    "government_finance_item",
    Column("year", SmallInteger, nullable=False),
    Column("government_id", Text, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("item_code", Text, nullable=False),
    Column("amount", BigInteger, nullable=False),
    Column("data_year", SmallInteger),
    Column("flag", Text),
    PrimaryKeyConstraint("year", "government_id", "item_code"),
)

#: ``level_code``: 0 federal (1992), 1 state and local, 2 state, 3 local, 5 county, 6 city, 7 township, 8 special district, 9 school district.
fact_government_finance_total = _statistics(
    "government_finance_total",
    Column("year", SmallInteger, nullable=False),
    Column("edition", Text, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("level_code", SmallInteger, nullable=False),
    Column("item_code", Text, nullable=False),
    Column("amount", BigInteger),
    Column("variation_pct", Numeric(12, 2)),
    PrimaryKeyConstraint("year", "edition", "state_fips", "level_code", "item_code"),
)

fact_government_finance_county = _statistics(
    "government_finance_county",
    Column("year", SmallInteger, nullable=False),
    Column("census_county", Text, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("item_code", Text, nullable=False),
    Column("amount", BigInteger, nullable=False),
    PrimaryKeyConstraint("year", "census_county", "item_code"),
)

fact_government_finance_county_area = _statistics(
    "government_finance_county_area",
    Column("year", SmallInteger, nullable=False),
    Column("census_county", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("postal", Text, nullable=False),
    Column("population_year", SmallInteger, nullable=False),
    Column("population", Integer),
    Column("county_geoid", Text, nullable=False),
    PrimaryKeyConstraint("year", "census_county"),
)

fact_government_finance_code = Table(
    "government_finance_code",
    SQLModel.metadata,
    Column("item_code", Text, primary_key=True),
    Column("title", Text, nullable=False),
    Column("documented_in", SmallInteger, nullable=False),
    schema="fact",
)


def _population(name: str, *columns: Column, key: tuple[str, ...] = ()) -> Table:
    """County population. ``series_end`` names the series: 2010, 2020 or 2025. A date near a census is in two series with different numbers."""
    return _statistics(
        name,
        Column("series_end", SmallInteger, nullable=False),
        Column("state_fips", Text, nullable=False),
        Column("county_fips", Text, nullable=False),
        Column("estimate_date", Date, nullable=False),
        Column("estimate_kind", Text, nullable=False),
        *columns,
        PrimaryKeyConstraint("series_end", "state_fips", "county_fips", "estimate_date", "estimate_kind", *key),
    )


_RACES = ("wa", "ba", "ia", "aa", "na", "tom", "wac", "bac", "iac", "aac", "nac")
_AGES = ("under5", "age513", "age1417", "age1824", "age16plus", "age18plus", "age1544", "age2544", "age4564", "age65plus", "age04", "age59", *(f"age{a}{a + 4}" for a in range(10, 85, 5)), "age85plus")

#: Races: w white, b Black, i American Indian or Alaska Native, a Asian, n Pacific Islander; ``a`` alone, ``ac`` alone or in combination,
#: ``tom`` two or more. ``nh`` not Hispanic, ``h`` Hispanic. ``age_from`` is empty in the row for all ages.
fact_county_population_group = _population(
    "county_population_group",
    Column("age_group", SmallInteger, nullable=False),
    Column("age_from", SmallInteger),
    Column("age_to", SmallInteger),
    Column("name", Text, nullable=False),
    *(Column(name, Integer) for name in ("tot_pop", "tot_male", "tot_female")),
    *(Column(f"{origin}{race}_{sex}", Integer) for origin, races in (("", _RACES), ("nh", ("", *_RACES)), ("h", ("", *_RACES))) for race in races for sex in ("male", "female")),
    key=("age_group",),
)

#: ``age`` 85 means 85 and older.
fact_county_population_single_age = _population(
    "county_population_single_age",
    Column("age", SmallInteger, nullable=False),
    Column("name", Text, nullable=False),
    *(Column(name, Integer) for name in ("tot_pop", "tot_male", "tot_female")),
    key=("age",),
)

fact_county_population_age_sex = _population(
    "county_population_age_sex",
    Column("name", Text, nullable=False),
    *(Column(name, Integer) for name in ("popestimate", "popest_male", "popest_fem")),
    *(Column(f"{age}_{sex}", Integer) for age in _AGES for sex in ("tot", "male", "fem")),
    *(Column(f"median_age_{sex}", Numeric(4, 1)) for sex in ("tot", "male", "fem")),
)


def _voting_columns() -> Iterator[Column]:
    """One column per published name, in the order of the layout list; its type follows the printed width."""
    for name, years in layout().items():
        first, last, decimals = next(iter(years.values()))
        width = last - first + 1
        if name in TEXT_COLUMNS:
            yield Column(name, Text, nullable=False)
        elif decimals:
            yield Column(name, Numeric(width, decimals))
        else:
            yield Column(name, SmallInteger if width <= 4 else Integer if width <= 9 else BigInteger)


#: Census voting survey: one surveyed person. Codes below zero mean "not asked", "refused" and the like.
fact_cps_voting_person = _statistics(
    "cps_voting_person",
    Column("year", SmallInteger, nullable=False),
    *_voting_columns(),
    PrimaryKeyConstraint("year", "qstnum", "occurnum"),
)

#: 161 weights of a person in ten-thousandths, as printed: the first is the full weight, the others are for margins of error.
fact_cps_voting_weight = _statistics(
    "cps_voting_weight",
    Column("year", SmallInteger, nullable=False),
    Column("qstnum", Integer, nullable=False),
    Column("occurnum", SmallInteger, nullable=False),
    Column("weights", ARRAY(Integer), nullable=False),
    PrimaryKeyConstraint("year", "qstnum", "occurnum"),
)


#: Columns of the BLS yearly jobs and wages file, in file order within each group.
JOBS_CODES = ("area_fips", "own_code", "industry_code", "agglvl_code", "size_code")
JOBS_LEVEL = ("annual_avg_estabs", "annual_avg_emplvl", "total_annual_wages", "taxable_annual_wages", "annual_contributions", "annual_avg_wkly_wage", "avg_annual_pay")
JOBS_QUOTIENT = tuple(f"lq_{name}" for name in JOBS_LEVEL)
JOBS_CHANGE = tuple(f"oty_{name}_{kind}" for name in JOBS_LEVEL for kind in ("chg", "pct_chg"))

#: One area, industry and ownership in one year, as printed: withheld figures are zero here and NULL in the view
#: ``fact.jobs_and_wages``. No foreign key and no default: ``repositories.compression`` compresses it where TimescaleDB is installed.
fact_jobs_and_wages_year = Table(
    "jobs_and_wages_year",
    SQLModel.metadata,
    Column("file_no", Integer, nullable=False),
    Column("source_line", Integer, nullable=False),
    *(Column(name, Text, nullable=False) for name in JOBS_CODES),
    Column("year", Integer, nullable=False),
    Column("disclosure_code", Text),
    *(Column(name, BigInteger, nullable=False) for name in JOBS_LEVEL),
    Column("lq_disclosure_code", Text),
    *(Column(name, Numeric(14, 2), nullable=False) for name in JOBS_QUOTIENT),
    Column("oty_disclosure_code", Text),
    *(Column(name, Numeric(14, 1) if name.endswith("pct_chg") else BigInteger, nullable=False) for name in JOBS_CHANGE),
    PrimaryKeyConstraint("year", "area_fips", "industry_code", "own_code", "size_code"),
    schema="fact",
)

#: What the codes of that table mean: ``kind`` is area, industry, own, agglvl or size.
fact_jobs_and_wages_code = _statistics(
    "jobs_and_wages_code",
    Column("kind", Text, nullable=False),
    Column("code", Text, nullable=False),
    Column("title", Text, nullable=False),
    PrimaryKeyConstraint("kind", "code"),
)

#: Census: the race, ethnicity and tribe groups of a census that its detailed files count, under the heading Census prints them below.
#: ``regional`` groups have wider margins of error. Codes are of one census only: 2010 numbered its groups otherwise.
fact_population_group = _statistics(
    "population_group",
    Column("census_year", SmallInteger, nullable=False),
    Column("group_code", Text, nullable=False),
    Column("group_name", Text, nullable=False),
    Column("heading", Text, nullable=False),
    Column("race_codes", Text, nullable=False),
    Column("regional", Boolean, nullable=False),
    PrimaryKeyConstraint("census_year", "group_code"),
)

#: What each line of a table by group counts. ``sex`` is 1 for male and 2 for female; ages include both ends, and 115 stands for "and over".
fact_population_group_line = _statistics(
    "population_group_line",
    Column("census_year", SmallInteger, nullable=False),
    Column("table_id", Text, nullable=False),
    Column("line_no", SmallInteger, nullable=False),
    Column("title", Text, nullable=False),
    Column("label", Text, nullable=False),
    Column("sex", SmallInteger),
    Column("age_from", SmallInteger),
    Column("age_to", SmallInteger),
    PrimaryKeyConstraint("census_year", "table_id", "line_no"),
)

#: People or homes of one group in one area. NULL is withheld by Census; a line that is not here was not published. Neither is a zero.
fact_population_group_count = _statistics(
    "population_group_count",
    Column("census_year", SmallInteger, nullable=False),
    Column("table_id", Text, nullable=False),
    Column("group_code", Text, nullable=False),
    Column("line_no", SmallInteger, nullable=False),
    Column("geoid", Text, nullable=False),
    Column("figure", Integer),
    PrimaryKeyConstraint("census_year", "table_id", "group_code", "line_no", "geoid"),
    Index("population_group_count_geoid_idx", "geoid"),
)
fact_population_group_count.comment = (
    "People (T01, T02) or homes (T03, T04) of one race, ethnicity or tribe group in one area. "
    "NULL = withheld by Census. No row = not published. Neither is zero. Counts carry random noise, so areas and groups do not add up."
)

#: IRS: tax returns that changed county between two filing years; ``year`` is the second. ``other_*`` is where they came from
#: (``direction`` in) or went to (out): a county, or a group of places whose codes the dataset guide lists.
#: ``part`` is 2 for the second of two different lines the IRS printed for one county and group (2012 and 2013).
fact_county_migration = _statistics(
    "county_migration",
    Column("year", SmallInteger, nullable=False),
    Column("direction", Text, nullable=False),
    *(Column(name, Text, nullable=False) for name in ("state_fips", "county_fips", "other_state_fips", "other_county_fips")),
    Column("part", SmallInteger, nullable=False),
    Column("withheld", Boolean, nullable=False),
    Column("postal", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("returns", Integer),
    Column("people", Integer),
    Column("income_thousands", BigInteger),
    Column("median_income", Integer),
    PrimaryKeyConstraint("state_fips", "county_fips", "year", "direction", "other_state_fips", "other_county_fips", "part"),
    CheckConstraint("direction IN ('in', 'out')", name="county_migration_direction_check"),
)

#: IRS income by county and tax year. Figures keep the publisher's names (``n`` counts returns, ``a`` is thousands of dollars); each has its
#: meaning as a comment. ``agi_class`` 0 is every return; the bounds of the others changed in 2012, so they are stored in dollars.
fact_county_income = _statistics(
    "county_income",
    Column("year", SmallInteger, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("county_fips", Text, nullable=False),
    Column("agi_class", SmallInteger, nullable=False),
    Column("agi_from", Integer),
    Column("agi_below", Integer),
    Column("postal", Text),
    Column("name", Text),
    *(Column(name, Numeric, comment=title) for name, (title, _) in income_columns().items()),
    PrimaryKeyConstraint("state_fips", "county_fips", "year", "agi_class"),
)

#: Census survey of school system finances by fiscal year. Figures keep the publisher's codes, each with its meaning as a comment; amounts are
#: thousands of dollars. ``system_id`` is the survey's own number (a new one since 2022, where ``idcensus`` still has the old); ``nces_id``
#: equals the code of a school district's boundary. ``data_year`` is the two-digit year the figures are from: some of 1992 and 1993 are older.
fact_school_finance = _statistics(
    "school_finance",
    Column("year", SmallInteger, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("system_id", Text, nullable=False),
    Column("idcensus", Text),
    Column("name", Text, nullable=False),
    Column("county_fips", Text),
    Column("nces_id", Text),
    Column("government_type", Text, nullable=False),
    Column("school_level", Text),
    Column("cbsa", Text),
    Column("csa", Text),
    Column("data_year", Text),
    Column("weight", Numeric),
    *(Column(name, Integer, comment=title) for name, (title, _) in school_columns().items()),
    PrimaryKeyConstraint("state_fips", "system_id", "year"),
    Index("school_finance_nces_idx", "nces_id", "year"),
)

#: Which figures of a system were not simply reported by the state: S other source, A adjusted, I imputed, M missing, N not applicable.
fact_school_finance_flag = _statistics(
    "school_finance_flag",
    Column("year", SmallInteger, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("system_id", Text, nullable=False),
    Column("flag", Text, nullable=False),
    Column("items", ARRAY(Text), nullable=False),
    PrimaryKeyConstraint("state_fips", "system_id", "year", "flag"),
)

#: Census's archive of each government's finances, 1967 and 1970-2012, on one classification; thousands of dollars. The three files of a year
#: are three tables with the same governments: revenue and totals, spending by function, and the rest with debt and holdings.
#: ``government_id`` is the nine-digit number valid in 2006, not the longer one of ``government_finance_item``.
fact_finance_history = _statistics(
    "finance_history",
    Column("year", SmallInteger, nullable=False),
    Column("government_id", Text, nullable=False),
    Column("id_changes", SmallInteger, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("government_type", SmallInteger, nullable=False),
    Column("census_county", Text),
    Column("name", Text),
    Column("census_region", Text),
    Column("weight", Integer, nullable=False),
    *(Column(name, Text) for name in (
        "fiscal_year_end", "data_year", "population_year", "dependent_school_year", "retirement_year", "school_level", "version", "revised",
        "data_flag", "jacket_unit", "zero_data", "imputed")),
    Column("population", Integer),
    *(Column(name, BigInteger, nullable=False, comment=title) for name, (_, title) in history_columns("a").items()),
    PrimaryKeyConstraint("government_id", "year"),
    Index("finance_history_year_idx", "year", "state_fips", "government_type"),
)

fact_finance_history_functions, fact_finance_history_debt = (
    _statistics(
        table,
        Column("year", SmallInteger, nullable=False),
        Column("government_id", Text, nullable=False),
        *(Column(name, BigInteger, nullable=False, comment=title) for name, (_, title) in history_columns(part).items()),
        PrimaryKeyConstraint("government_id", "year"),
    )
    for table, part in (("finance_history_functions", "b"), ("finance_history_debt", "c"))
)

fact_finance_history_government = _statistics(
    "finance_history_government",
    Column("government_id", Text, primary_key=True),
    Column("id_changes", SmallInteger, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("government_type", SmallInteger, nullable=False),
    Column("census_county", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("census_region", Text),
    Column("version", Text, nullable=False),
    Column("jacket_unit", Text, nullable=False),
    Column("zero_data", Text, nullable=False),
    Column("population", Integer, nullable=False),
    Column("first_year", SmallInteger, nullable=False),
    Column("last_year", SmallInteger, nullable=False),
)

fact_finance_history_id_change = _statistics(
    "finance_history_id_change",
    Column("government_id", Text, nullable=False),
    Column("previous_id", Text, nullable=False),
    Column("change_number", SmallInteger, nullable=False),
    Column("changes", SmallInteger, nullable=False),
    Column("previous_id_reused", SmallInteger, nullable=False),
    Column("name", Text, nullable=False),
    Column("version", Text, nullable=False),
    Column("jacket_unit", Text, nullable=False),
    Column("first_year", SmallInteger, nullable=False),
    Column("last_year", SmallInteger, nullable=False),
    Column("added_on", Date, nullable=False),
    Column("applied_on", Date),
    Column("reason", SmallInteger, nullable=False),
    Column("note", Text),
    PrimaryKeyConstraint("government_id", "change_number", "previous_id"),
)

#: Finances of school systems and public colleges, fiscal years 1987-1991; thousands of dollars. ``system_id`` is Census's number then, up to 17
#: characters; codes and weights are kept as printed. NULL: the figure is not in the file of that year.
fact_school_finance_early = _statistics(
    "school_finance_early",
    Column("year", SmallInteger, nullable=False),
    Column("state_fips", Text, nullable=False),
    Column("system_id", Text, nullable=False),
    Column("name", Text),
    Column("government_type", Text, nullable=False),
    *(Column(name, Text) for name in ("school_level", "region", "county_name", "fips_code", "nces_code")),
    Column("reference_enrollment", Integer),
    *(Column(name, Text) for name in ("reference_enrollment_year", "sample_weight", "weight_code", "fiscal_year_end", "data_year", "data_year_dependent")),
    *(Column(name, BigInteger, comment=title) for name, (title, _) in early_school_columns().items()),
    PrimaryKeyConstraint("system_id", "year"),
    Index("school_finance_early_year_idx", "year", "state_fips"),
)

#: FEC official results: every line of the published sheets. ``kind`` is candidate, combined (one candidate's parties together), total, repeat or
#: note; add up only candidate. ``fec_ids`` are the valid ids printed; ``fec_id_printed`` holds anything else the publisher put there.
fact_election_line = _statistics(
    "election_line",
    Column("year", SmallInteger, nullable=False),
    Column("sheet", Text, nullable=False),
    Column("entry", Integer, nullable=False),
    Column("contest", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("state", Text),
    Column("office", Text),
    Column("district", Text),
    Column("term", Text),
    Column("district_printed", Text),
    Column("fec_ids", ARRAY(Text)),
    *(Column(name, Text) for name in ("fec_id_printed", "name", "first_name", "last_name", "party", "incumbent", "label", "primary_winner", "general_winner")),
    Column("electoral_votes", SmallInteger),
    Column("election_date", Date),
    Column("vacancy", Text),
    Column("notes", Text),
    PrimaryKeyConstraint("year", "sheet", "entry"),
    CheckConstraint("kind IN ('candidate', 'combined', 'total', 'repeat', 'note')", name="election_line_kind_check"),
    CheckConstraint("office IN ('H', 'S', 'P')", name="election_line_office_check"),
)

#: The votes of a line in one round; ``votes_printed`` is set where the sheet prints more than a number, such as Unopposed or [81,325].
fact_election_vote = _statistics(
    "election_vote",
    Column("year", SmallInteger, nullable=False),
    Column("sheet", Text, nullable=False),
    Column("entry", Integer, nullable=False),
    Column("stage", Text, nullable=False),
    Column("votes", BigInteger),
    Column("share", Numeric),
    Column("votes_printed", Text),
    Column("share_printed", Text),
    PrimaryKeyConstraint("year", "sheet", "entry", "stage"),
)

#: What a party label meant in a year; ``state`` is empty for the national guide and set for the 2024 ballots, whose labels differ by state.
fact_election_party = _statistics(
    "election_party",
    Column("year", SmallInteger, nullable=False),
    Column("state", Text, nullable=False),
    Column("code", Text, nullable=False),
    Column("party_name", Text, nullable=False),
    PrimaryKeyConstraint("year", "state", "code"),
)

#: Offices that answered the Election Administration and Voting Survey, once for each file of a year. ``edition`` 1 is the national file and 2 a
#: file one state sent later. ``copy`` counts offices with the same code (213 in 2014). Join on year, edition, area and copy, after
#: taking one row per office: before 2016 an office has a row for every section it answered. In 2012 the names in part A are shifted by one line
#: in 736 towns, so prefer another part.
fact_election_survey_area = _statistics(
    "election_survey_area",
    Column("year", SmallInteger, nullable=False),
    Column("edition", SmallInteger, nullable=False),
    Column("part", Text, nullable=False),
    Column("area", Text, nullable=False),
    Column("copy", SmallInteger, nullable=False),
    Column("state", Text, nullable=False),
    Column("name", Text),
    Column("county_fips", Text),
    Column("local_code", Text),
    Column("fips_code_printed", Text),
    PrimaryKeyConstraint("year", "edition", "part", "area", "copy"),
    CheckConstraint("edition IN (1, 2)", name="election_survey_area_edition_check"),
    Index("election_survey_area_county_idx", "county_fips", "year"),
)

#: One answer: a number, a reason for having none, or text. ``printed`` is set where the cell says more than the number or reason. A blank is no row.
fact_election_survey_answer = _statistics(
    "election_survey_answer",
    Column("year", SmallInteger, nullable=False),
    Column("edition", SmallInteger, nullable=False),
    Column("area", Text, nullable=False),
    Column("copy", SmallInteger, nullable=False),
    Column("item", Text, nullable=False),
    Column("value", Numeric),
    Column("reason", Text),
    Column("printed", Text),
    PrimaryKeyConstraint("year", "item", "area", "copy", "edition"),
    CheckConstraint("reason IN ('not_available', 'not_applicable', 'skipped', 'unexplained')", name="election_survey_answer_reason_check"),
    CheckConstraint("num_nonnulls(value, reason, printed) > 0 AND num_nonnulls(value, reason) < 2", name="election_survey_answer_one_check"),
)

#: What a question was in a year: the same code can ask something else in another year. ``title`` is empty where the code book has none.
fact_election_survey_item = _statistics(
    "election_survey_item",
    Column("year", SmallInteger, nullable=False),
    Column("item", Text, nullable=False),
    Column("title", Text),
    Column("answers", Text),
    Column("published_valid", Integer),
    PrimaryKeyConstraint("year", "item"),
)


def _new_adults(table: str, period: str, figures: tuple[str, ...], comments: tuple[str, str]) -> list[Table]:
    """A table of states and the table of its national rows. ``not_applicable`` names the columns that print N/A."""
    def columns(*place: Column) -> list[Column]:
        return [*place, *(Column(figure, BigInteger) for figure in figures), Column("not_applicable", ARRAY(Text)),
                Column("updated_year", SmallInteger, nullable=False), Column("updated_month", SmallInteger, nullable=False), Column("note", Text)]

    made = [
        _statistics(table, *columns(Column("state_fips", Text, nullable=False), Column(period, Date, nullable=False), Column("name", Text, nullable=False)),
                    PrimaryKeyConstraint("state_fips", period)),
        _statistics(NATION[table], *columns(Column(period, Date, nullable=False)), PrimaryKeyConstraint(period)),
    ]
    for part, comment in zip(made, comments, strict=True):
        part.comment = comment
    return made


#: CMS: people in Medicaid and in its new adult group, by state and month; ``month`` is its first day.
fact_medicaid_new_adult_enrollment, fact_medicaid_new_adult_enrollment_nation = _new_adults("medicaid_new_adult_enrollment", "month", PEOPLE_COLUMNS, (
    "People in Medicaid and in its new adult group, by state and month (CMS). No number: not reported, or N/A where not_applicable names the column.",
    "The national row of the same file, kept apart so that a sum over states is right. CMS prints none for October 2016 to September 2017."))
#: CMS: dollars spent on Medicaid and on its new adult group, by state and quarter, in all (``_total``) and by the federal government (``_federal``).
fact_medicaid_new_adult_spending, fact_medicaid_new_adult_spending_nation = _new_adults("medicaid_new_adult_spending", "quarter_end", DOLLAR_COLUMNS, (
    "Dollars spent on Medicaid and on its new adult group, by state and quarter (CMS-64). Corrections of earlier quarters can make an amount negative.",
    "The national row of the same file, kept apart so that a sum over states is right."))
