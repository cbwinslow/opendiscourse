"""Every time series of the Bureau of Labor Statistics in one set of tables (ADR 0016)."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    Table,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel


def _survey() -> Column:
    return Column("survey", Text, ForeignKey("fact.bls_survey.survey", ondelete="CASCADE"), nullable=False)


bls_survey = Table(
    "bls_survey", SQLModel.metadata,
    Column("survey", Text, primary_key=True, comment="The two letters BLS uses, such as cu; every series ID starts with them."),
    Column("survey_no", SmallInteger, nullable=False, unique=True, comment="Series numbers of a survey run from survey_no * 1,000,000,000."),
    Column("title", Text, comment="The name in BLS's own guide; empty where the folder has none."),
    Column("series_count", Integer, nullable=False),
    Column("value_count", BigInteger, nullable=False),
    Column("aspect_count", BigInteger, nullable=False),
    Column("undescribed_count", Integer, nullable=False, comment="Series that have values but no line in the published list of series; they are stored with their ID alone."),
    Column("first_year", SmallInteger), Column("last_year", SmallInteger),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    schema="fact", comment="The BLS surveys that are loaded, each as a whole.",
)
bls_file = Table(
    "bls_file", SQLModel.metadata,
    _survey(),
    Column("file_name", Text, nullable=False),
    Column("use", Text, nullable=False, comment="series, value, aspect, code, or kept (a guide or list that is kept as a file and not read)."),
    Column("line_count", BigInteger, comment="Lines read, without the header. The same value can be printed in several files and is stored once."),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    PrimaryKeyConstraint("survey", "file_name"),
    schema="fact", comment="The kept files each BLS survey was loaded from.",
)
bls_code_column = Table(
    "bls_code_column", SQLModel.metadata,
    _survey(),
    Column("position", SmallInteger, nullable=False, comment="Place in bls_series.codes, from 1."),
    Column("name", Text, nullable=False, comment="The published column without _code; the same name in bls_code explains its codes."),
    PrimaryKeyConstraint("survey", "position"),
    schema="fact", comment="What each place in bls_series.codes holds, for each survey.",
)
bls_code = Table(
    "bls_code", SQLModel.metadata,
    _survey(),
    Column("name", Text, nullable=False, comment="The file the code comes from, such as area, item, period or footnote."),
    Column("line_no", Integer, nullable=False, comment="Line in the file, which is BLS's own order."),
    Column("code", Text),
    Column("title", Text),
    Column("details", JSONB, comment="The other columns of the line under their published names, such as display_level and naics_code."),
    PrimaryKeyConstraint("survey", "name", "line_no"),
    schema="fact", comment="What each BLS code means.",
)
bls_series = Table(
    "bls_series", SQLModel.metadata,
    Column("series_no", BigInteger, primary_key=True, autoincrement=False, comment="Survey number * 1,000,000,000 plus the place of the ID in the sorted survey. It can change when a survey is loaded again."),
    Column("series_id", Text(collation="C"), nullable=False),
    Column("title", Text),
    Column("codes", ARRAY(Text), comment="The survey's codes in the order of bls_code_column."),
    Column("notes", Text, comment="Footnote codes, explained in bls_code under the name footnote."),
    Column("begin_year", SmallInteger), Column("begin_period", Text), Column("end_year", SmallInteger), Column("end_period", Text),
    schema="fact", comment="Every BLS series. Look one up with fact.bls_find(series_id).",
)


def _values(name: str, comment: str, *extra: Column, key: tuple[str, ...] = ()) -> Table:
    return Table(
        name, SQLModel.metadata,
        Column("series_no", BigInteger, nullable=False),
        Column("year", SmallInteger, nullable=False),
        Column("period", Text(collation="C"), nullable=False, comment="M01-M12 months, M13 the year's average, Q01-Q04 quarters, S01-S02 half years, A01 the year; bls_code under the name period has the survey's own list."),
        *extra,
        Column("value", Numeric, comment="As printed, with its decimals. Empty where BLS prints a dash or nothing."),
        Column("notes", Text, comment="Footnote codes, explained in bls_code under the name footnote."),
        PrimaryKeyConstraint("series_no", "year", "period", *key),
        schema="fact", comment=comment,
    )


bls_value = _values("bls_value", "Every published BLS value once, by series and period.")
bls_aspect = _values(
    "bls_aspect", "More about a BLS value, such as its standard error or a 12-month change.",
    Column("aspect_type", Text(collation="C"), nullable=False),
    Column("value_text", Text, comment="The entry where it is not a number, such as S-Jan. 2012."),
    key=("aspect_type",),
)
