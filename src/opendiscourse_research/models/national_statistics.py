"""Published national statistics for places, one typed table per kind of file.

Every row carries ``file_no``, which names its published file in ``fact.statistics_file``, and its line there.
``ingestion.national_statistics`` loads them. Codes stay text because their leading zeros count.
"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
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
