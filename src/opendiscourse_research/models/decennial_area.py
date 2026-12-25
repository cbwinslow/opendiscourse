"""Tables for the complete decennial census: every published table for every area down to the block.

The shape is that of ``acs_area``: ``fact.decennial_value`` holds one row per table and area with the figures in published
order and two short keys, and the other tables say what the keys stand for. ``repositories.compression`` packs it where
TimescaleDB is installed. ADR 0012 has the measurements.
"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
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

#: The publisher's area list (geographic header of 2020), column for column, in lower case; names from Census's own SAS program.
_COLUMNS = """
    fileid stusab sumlev geovar geocomp chariter cifsn logrecno geoid geocode region division state statens county countycc countyns
    cousub cousubcc cousubns submcd submcdcc submcdns estatefp estatecc estatens concit concitcc concitns place placecc placens tract blkgrp
    block aianhh aihhtli aianhhfp aianhhcc aianhhns aits aitsfp aitscc aitsns ttract btbg anrc anrccc anrcns cbsa memi csa metdiv necta nmemi
    cnecta nectadiv cbsapci nectapci ua uatype ur cd116 cd118 cd119 cd120 cd121 sldu18 sldu22 sldu24 sldu26 sldu28 sldl18 sldl22 sldl24
    sldl26 sldl28 vtd vtdi zcta sdelm sdsec sduni puma arealand areawatr basename name funcstat gcuni pop100 hu100 intptlat intptlon lsadc
    partflag uga
"""
AREA_COLUMNS_2020 = _COLUMNS.split()
#: What only the area list of 2010 has: size classes, the number of a tribal subdivision, and the districts in force then.
_ONLY_2010 = ["countysc", "cousubsc", "placesc", "concitsc", "aitsce", "cbsasc", "nectasc", "aianhhsc", "csasc", "cnectasc", "cd111", "sldu10", "sldl10", "uasc"]
#: What only the area list of 2000 has: the metro areas of that time, central cities, 3-digit ZIP areas, traffic zones and its own districts.
_ONLY_2000 = ["statece", "placedc", "msacmsa", "masc", "cmsa", "macci", "pmsa", "necma", "necmacci", "necmasc", "exi", "cd106", "sldu00", "sldl00", "zcta3", "taz", "puma1",
              "macc", "uacp"]
AREA_COLUMNS = [*AREA_COLUMNS_2020, *_ONLY_2010, *_ONLY_2000]
#: Columns that are numbers; every other one is a code or a name. Land and water are square metres.
AREA_NUMBERS = {"logrecno": "integer", "arealand": "bigint", "areawatr": "bigint", "pop100": "integer", "hu100": "integer",
                "intptlat": "numeric", "intptlon": "numeric"}
_TYPES = {"integer": Integer, "bigint": BigInteger, "numeric": Numeric}


def _artifact() -> Column:
    return Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False)


#: One area of one census. ``area_no`` is the file (0 for the nation, else the state's code) times ten million plus the area's line number in it.
#: The districts of a later Congress lie five million (118th) or six million (119th) further on among the numbers of their state.
fact_decennial_area = Table(
    "decennial_area",
    SQLModel.metadata,
    Column("census_year", SmallInteger, primary_key=True, autoincrement=False),
    Column("area_no", Integer, primary_key=True, autoincrement=False),
    *(Column(name, _TYPES.get(AREA_NUMBERS.get(name, ""), Text), nullable=name not in ("geoid", "sumlev", "geocomp")) for name in AREA_COLUMNS),
    _artifact(),
    UniqueConstraint("geoid", "census_year", name="decennial_area_geoid_key"),
    Index("decennial_area_level_idx", "census_year", "sumlev", "geocomp", "state"),
    schema="fact",
)

#: One loaded table; written in the transaction that proved its figures.
fact_decennial_table = Table(
    "decennial_table",
    SQLModel.metadata,
    Column("table_key", Integer, primary_key=True, autoincrement=False),
    Column("census_year", SmallInteger, nullable=False),
    Column("product", Text, nullable=False),
    Column("table_id", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("universe", Text),
    Column("file_part", SmallInteger, nullable=False),
    Column("field_count", SmallInteger, nullable=False),
    Column("area_count", Integer, nullable=False),
    Column("source_digest", Text, nullable=False, comment="Checksum of the checksums of every file the table was read from"),
    _artifact(),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    UniqueConstraint("census_year", "product", "table_id", name="decennial_table_table_id_key"),
    schema="fact",
)

#: One figure of a table: its place in the list, its published name and its label.
fact_decennial_field = Table(
    "decennial_field",
    SQLModel.metadata,
    Column("table_key", Integer, ForeignKey("fact.decennial_table.table_key", ondelete="CASCADE"), primary_key=True, autoincrement=False),
    Column("position", SmallInteger, primary_key=True, autoincrement=False),
    Column("field_id", Text, nullable=False),
    Column("label", Text, nullable=False),
    UniqueConstraint("field_id", "table_key", name="decennial_field_field_id_key"),
    schema="fact",
)

#: Every figure of one table for one area. No foreign keys, for the reason given at ``fact.acs_area_value``.
fact_decennial_value = Table(
    "decennial_value",
    SQLModel.metadata,
    Column("table_key", Integer, primary_key=True, autoincrement=False),
    Column("area_no", Integer, primary_key=True, autoincrement=False),
    Column("figures", ARRAY(Float(53)), nullable=False),
    schema="fact",
)
