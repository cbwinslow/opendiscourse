"""Tables for the complete ACS area release: every published table for every published area.

``fact.acs_area_value`` holds one row per table and area, with the numbers in published order. It carries only two
short keys, because it has hundreds of millions of rows; the other tables say what the keys stand for. It is an
ordinary table that ``repositories.compression`` turns into a compressed one where TimescaleDB is installed.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel


def _names(words: str) -> list[str]:
    """Split a block of column names."""
    return words.split()


#: The publisher's place list, column for column, in lower case.
AREA_COLUMNS = _names("""
    fileid stusab sumlevel component us region division state county cousub place tract blkgrp concit aianhh aianhhfp aihhtli aits aitsfp
    anrc cbsa csa metdiv macc memi necta cnecta nectadiv ua cdcurr sldu sldl zcta5 submcd sdelm sdsec sduni ur pci puma5 geo_id name bttr
    btbg tl_geo_id
""")


#: What only the releases before 2021 print: the place's number within its state file, and its code in the older spelling.
OLDER_COLUMNS = ["logrecno", "published_geo_id"]
_OLDER_COMMENTS = {
    "logrecno": "Record number within the state file, only in releases before 2021",
    "published_geo_id": "The code as releases before 2021 print it (05000US51059); geo_id holds the later spelling (0500000US51059) for every year",
}


def _artifact(name: str = "source_artifact_id", **options: Any) -> Column:
    return Column(name, PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), **{"nullable": False, **options})


#: One place in one release. ``area_no`` is its line in the publisher's list, so it means nothing outside its release.
fact_acs_area = Table(
    "acs_area",
    SQLModel.metadata,
    Column("release_year", SmallInteger, primary_key=True, autoincrement=False),
    Column("window_years", SmallInteger, primary_key=True, autoincrement=False),
    Column("area_no", Integer, primary_key=True, autoincrement=False),
    *(Column(name, Text, nullable=name != "geo_id") for name in AREA_COLUMNS),
    *(Column(name, Text, comment=_OLDER_COMMENTS[name]) for name in OLDER_COLUMNS),
    _artifact(),
    UniqueConstraint("geo_id", "release_year", "window_years", name="acs_area_geo_id_key"),
    Index("acs_area_level_idx", "release_year", "window_years", "sumlevel", "component"),
    Index("acs_area_level_area_no_idx", "release_year", "window_years", "sumlevel", "component", "area_no"),
    schema="fact",
)

#: One loaded table of one release; written in the transaction that proved its values.
fact_acs_area_table = Table(
    "acs_area_table",
    SQLModel.metadata,
    Column("table_key", Integer, primary_key=True, autoincrement=False),
    Column("release_year", SmallInteger, nullable=False),
    Column("window_years", SmallInteger, nullable=False),
    Column("table_id", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("universe", Text),
    Column("subject", Text),
    Column("source_member", Text, nullable=False),
    Column("field_count", SmallInteger, nullable=False),
    Column("has_margins", Boolean, nullable=False),
    Column("area_count", Integer, nullable=False),
    _artifact(),
    _artifact("second_artifact_id", nullable=True, comment="The archive with tracts and block groups, in five-year releases before 2021"),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    UniqueConstraint("release_year", "window_years", "table_id", name="acs_area_table_table_id_key"),
    CheckConstraint("window_years IN (1, 5)", name="acs_area_table_window_check"),
    schema="fact",
)

#: One line of the publisher's table description. ``position`` is the number's place in the lists; headings have none.
fact_acs_area_field = Table(
    "acs_area_field",
    SQLModel.metadata,
    Column("table_key", Integer, ForeignKey("fact.acs_area_table.table_key", ondelete="CASCADE"), primary_key=True, autoincrement=False),
    Column("line", Numeric, primary_key=True, autoincrement=False),
    Column("position", SmallInteger),
    Column("field_id", Text),
    Column("indent", SmallInteger),
    Column("label", Text, nullable=False),
    Column("value_type", Text),
    UniqueConstraint("table_key", "position", name="acs_area_field_position_key"),
    schema="fact",
)

#: Every number of one table for one place. No foreign keys: the loader takes both keys from the tables above and
#: proves every value against the published file, and checking two links for each of 300 million rows is not free.
fact_acs_area_value = Table(
    "acs_area_value",
    SQLModel.metadata,
    Column("table_key", Integer, primary_key=True, autoincrement=False),
    Column("area_no", Integer, primary_key=True, autoincrement=False),
    Column("estimates", ARRAY(Float(53)), nullable=False),
    Column("margins", ARRAY(Float(53))),
    schema="fact",
)
