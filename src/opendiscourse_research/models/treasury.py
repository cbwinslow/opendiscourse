"""One table for each table of the Treasury's Fiscal Data service, made from the saved catalogue; ``ingestion.treasury_tables`` loads them."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Column,
    Date,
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
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

from ..ingestion.treasury_tables import MARKED, PublishedTable, tables

_TYPES = {"text": Text, "date": Date, "smallint": SmallInteger, "bigint": BigInteger, "numeric": Numeric}

treasury_published_table = Table(
    "published_table", SQLModel.metadata,
    Column("table_name", Text, primary_key=True),
    Column("dataset", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("description", Text, nullable=False),
    Column("row_means", Text, nullable=False),
    Column("update_frequency", Text, nullable=False),
    Column("api_path", Text, nullable=False),
    Column("first_date", Date),
    Column("last_date", Date),
    Column("last_updated", Date),
    schema="treasury", comment="Start here: every table the Treasury publishes in Fiscal Data, what it is about and what one row means.",
)

treasury_published_column = Table(
    "published_column", SQLModel.metadata,
    Column("table_name", Text, ForeignKey("treasury.published_table.table_name"), nullable=False),
    Column("position", SmallInteger, nullable=False),
    Column("column_name", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("published_type", Text, nullable=False),
    Column("stored_type", Text, comment="Empty for a column that only repeats a part of record_date and is not stored."),
    Column("meaning", Text, nullable=False),
    PrimaryKeyConstraint("table_name", "column_name"),
    schema="treasury", comment="Every column the Treasury publishes, with its own title and meaning.",
)

treasury_table_file = Table(
    "table_file", SQLModel.metadata,
    Column("table_name", Text, ForeignKey("treasury.published_table.table_name"), nullable=False),
    Column("year", SmallInteger, nullable=False, comment="The year the file holds; 0 when it holds the whole table."),
    Column("row_count", Integer, nullable=False),
    Column("stated_count", Integer, nullable=False, comment="Rows the Treasury says there are. Larger than row_count where it serves fewer than it states."),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    PrimaryKeyConstraint("table_name", "year"),
    schema="treasury", comment="The kept file each table, or year of a table, was loaded from.",
)


def _table(published: PublishedTable) -> Table:
    indexes = [Index(f"{published.name}_{published.by_year}_idx", published.by_year)] if published.by_year else []
    marks = [Column("marks", Text, comment="Amounts printed as an asterisk instead of a number, by column. The Treasury uses it for an amount below $500 thousand; the amount itself is empty here.")] if published.name in MARKED else []
    meaning = " ".join(f"{published.title}. {published.row_means}".split())
    return Table(published.name, SQLModel.metadata, *(Column(c.name, _TYPES[str(c.stored_type)], comment=c.meaning or None) for c in published.stored), *marks, *indexes,
                 schema="treasury", comment=meaning)


treasury_tables = {name: _table(published) for name, published in tables().items()}
