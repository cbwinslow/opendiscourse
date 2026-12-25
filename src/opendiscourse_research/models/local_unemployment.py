"""Tables for the Local Area Unemployment Statistics of the Bureau of Labor Statistics; ``ingestion.local_unemployment`` loads them."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    Table,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

_AREA = "fact.local_unemployment_area.area_code"

#: Every area we asked BLS about. ``published`` is false where BLS answered that it has no such series, so nothing is left out unseen.
#: ``geoid`` is the Census code the area was asked by; it is empty for groups of states.
fact_local_unemployment_area = Table(
    "local_unemployment_area", SQLModel.metadata,
    Column("area_code", Text, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("geoid", Text),
    Column("name", Text),
    Column("published", Boolean, nullable=False),
    Column("checked_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    CheckConstraint("kind IN ('state', 'division', 'county', 'metro', 'city')", name="local_unemployment_area_kind_check"),
    Index("local_unemployment_area_geoid_idx", "geoid", "kind"),
    schema="fact",
)

#: One area in one month; ``month`` 13 is the average of the year as BLS prints it. ``notes`` holds the printed codes: P preliminary, N not available.
fact_local_unemployment = Table(
    "local_unemployment", SQLModel.metadata,
    Column("area_code", Text, ForeignKey(_AREA), nullable=False),
    Column("seasonally_adjusted", Boolean, nullable=False),
    Column("year", SmallInteger, nullable=False),
    Column("month", SmallInteger, nullable=False),
    Column("unemployment_rate", Numeric),
    Column("unemployed", BigInteger),
    Column("employed", BigInteger),
    Column("labor_force", BigInteger),
    Column("employment_ratio", Numeric),
    Column("participation_rate", Numeric),
    Column("population", BigInteger),
    Column("notes", ARRAY(Text), comment="Codes BLS prints beside a figure: P preliminary, N not available. A figure without a number is NULL."),
    PrimaryKeyConstraint("area_code", "seasonally_adjusted", "year", "month"),
    CheckConstraint("month BETWEEN 1 AND 13", name="local_unemployment_month_check"),
    Index("local_unemployment_period_idx", "year", "month"),
    schema="fact",
    comment="Local Area Unemployment Statistics (BLS): one area in one month; month 13 is the average of the year.",
)

#: Which years of an area were loaded, from which kept answer, and when: the loader resumes and refreshes by it.
fact_local_unemployment_window = Table(
    "local_unemployment_window", SQLModel.metadata,
    Column("area_code", Text, ForeignKey(_AREA), nullable=False),
    Column("seasonally_adjusted", Boolean, nullable=False),
    Column("first_year", SmallInteger, nullable=False),
    Column("row_count", Integer, nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    PrimaryKeyConstraint("area_code", "seasonally_adjusted", "first_year"),
    schema="fact",
)
