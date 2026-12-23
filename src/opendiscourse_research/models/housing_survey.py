"""Tables for the American Housing Survey, one row per published record.

The survey has thousands of columns that change almost completely between redesigns, and single files hold up to
2,290 of them, more than a PostgreSQL table can. Each record therefore keeps its codes and its numbers in two typed
lists, and ``fact.ahs_column`` names every position. ``ingestion.housing_survey`` loads them.
"""

from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Table,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

_FILE = ["survey_year", "sample", "record_type"]

#: One row per published CSV: which sample and kind of record, how many, and the retained file it came from.
fact_ahs_file = Table(
    "ahs_file",
    SQLModel.metadata,
    Column("survey_year", SmallInteger, primary_key=True, autoincrement=False),
    Column("sample", Text, primary_key=True),
    Column("record_type", Text, primary_key=True),
    Column("source_member", Text, nullable=False),
    Column("record_count", Integer, nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("sample IN ('national', 'metropolitan')", name="ahs_file_sample_check"),
    schema="fact",
)

#: The name and place of every published column; a column without a row was not in that file.
fact_ahs_column = Table(
    "ahs_column",
    SQLModel.metadata,
    Column("survey_year", SmallInteger, primary_key=True, autoincrement=False),
    Column("sample", Text, primary_key=True),
    Column("record_type", Text, primary_key=True),
    Column("column_name", Text, primary_key=True),
    Column("value_kind", Text, nullable=False),
    Column("list_position", SmallInteger, nullable=False),
    Column("file_position", SmallInteger, nullable=False),
    CheckConstraint("value_kind IN ('code', 'number')", name="ahs_column_value_kind_check"),
    ForeignKeyConstraint(_FILE, [f"fact.ahs_file.{c}" for c in _FILE], name="ahs_column_file_fkey", ondelete="CASCADE"),
    schema="fact",
)

#: One home, person, move, mortgage or renovation project, exactly as published.
fact_ahs_record = Table(
    "ahs_record",
    SQLModel.metadata,
    Column("survey_year", SmallInteger, primary_key=True, autoincrement=False),
    Column("sample", Text, primary_key=True),
    Column("record_type", Text, primary_key=True),
    Column("record_number", Integer, primary_key=True, autoincrement=False),
    Column("control", Text, nullable=False),
    Column("codes", ARRAY(Text), nullable=False),
    Column("numbers", ARRAY(Numeric), nullable=False),
    ForeignKeyConstraint(_FILE, [f"fact.ahs_file.{c}" for c in _FILE], name="ahs_record_file_fkey", ondelete="CASCADE"),
    Index("ahs_record_control_idx", "survey_year", "sample", "control"),
    schema="fact",
)
