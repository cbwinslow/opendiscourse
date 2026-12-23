"""Tables for the American Community Survey's 1996-1998 test counties, one row per published home or person.

The survey was tried out in seven county areas before it covered the country. Its records have other columns and codes than
the national files from 2000, and must never be added to national figures, so they have tables of their own.
``ingestion.test_counties`` loads them.
"""

from __future__ import annotations

from sqlalchemy import (
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    Table,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

#: Published fields in file order after the record type: name:width, and # for a number. Census data dictionary 1996-1998.
_HOUSING = """
    serialno:7 division:1 state:2 puma:5 adjust98:7# msapmsa:4 houswgt:4# persons:2# gqinst:1 units:2 rooms:1 tenure:1 acres:1
    commuse:1 value:2 rent:2 meals:1 vacancy1:1 vacancy2:1 vacancy3:1 vacancy4:1 lenthres:1 bedrooms:1 plumbing:1 kitchen:1
    telephon:1 vehicles:1 fuelheat:1 water:1 sewage:1 aircond:1 cntheat:1 decbuilt:1 condo:1 agsales:1 eleccost:3# gascost:3#
    watrcost:4# fuelcost:4# schlfood:1 heatcool:1 foodstmp:4# rentsub:1 pubhous:1 rtaxamt:2 insamt:4# mortgag:1 mortgag3:4#
    taxincl:1 insincl:1 mortgag2:1 mortamt2:4# condofee:4# moblhome:4# rgrent:4# rgrapi:2 rownrcst:4# rnsmocpi:3# rrentunt:1
    rvalunt:1 rfaminc:7# rhhinc:7# rwrkrlyr:1 rhhlang:1 rlingiso:1 rhhfamtp:1 rnoc:2# rfampers:2# rrelchl:2# rnonrel:1 r18undr:1
    r60over:1 r65over:1 rsubfam:1 aunits:1 arooms:1 atenure:1 aacres:1 acommuse:1 avalue:1 arent:1 ameals:1 avacncy2:1 avacncy3:1
    avacncy4:1 alnthres:1 abedroom:1 aplumbng:1 akitchen:1 aphone:1 avehicle:1 afuel:1 awater:1 asewer:1 aaircond:1 acntheat:1
    adecbilt:1 aagsales:1 aeleccst:1 agascst:1 awatrcst:1 afuelcst:1 aschlfod:1 aheatcol:1 afoodstm:1 arentsub:1 apubhous:1
    ataxamt:1 ainsamt:1 amortg:1 amortg3:1 ataxincl:1 ainsincl:1 amortg2:1 amrtamt2:1 acndofee:1 amoblhme:1
"""
_PERSON = """
    serialno:7 relat:2 sex:1 race:2 multrace:1 age:2# marital:1 pwgt:4# remplpar:2 rpob:2 rspouse:1 rownchl:1 ragechl:1 rrelchl:1
    subfamn:1 subfamr:1 hispanic:3 poverty:3# pob:3 citizen:1 immigr:1 school:1 yearsch:2 ancstry:3 mobility:1 migstate:2 filler:2
    migcty:3 rmigstct:2 rmigmtro:2 lang1:1 lang2:3 english:1 military:1 rvetser:2 aug90:1 sept80:1 may75:1 vietnam:1 feb55:1
    korea:1 wwii:1 othrser:1 yrsser:2# visndif:1 heardif:1 walkdif:1 goutdif:1 workdif:1 fertil:2# rlabor:1 worklwk:1 hourlwk:2#
    powstate:2 filler:2 powcty:3 means:1 riders:2 depart:4 travtime:3# layoff:1 tmpabsnt:1 looking:1 avail:1 lastwrk:1 industry:3
    occup:3 class:1 weeklyr:2# hourlyr:2# rearning:6# rpincome:6# income1:6# income2:6# income3:5# income4:5# income5:5#
    income6:5# income7:5# arelat:1 asex:1 arace:1 aage:1 amarital:1 ahispan:1 abirthpl:1 acitizen:1 aimmigr:1 aschool:1
    ayearsch:1 aancstry:1 amoblty:1 amigst:1 amigcty:1 alang1:1 alang2:1 aenglish:1 avetser:1 aservper:1 ayrsser:1 avisndif:1
    aheardif:1 awalkdif:1 agoutdif:1 aworkdif:1 afertil:1 alabor:1 ahourlwk:1 apowst:1 apowcty:1 ameans:1 ariders:1 adepart:1
    atravtme:1 alstwrk:1 aindustr:1 aoccup:1 aclass:1 aweeklyr:1 ahourlyr:1 aincome1:1 aincome2:1 aincome3:1 aincome4:1
    aincome5:1 aincome6:1 aincome7:1
"""


def layout(record_type: str) -> list[tuple[str, int, int, bool]]:
    """(name, first character counted from 1, width, is a number) of every field after the record type letter."""
    fields, start = [], 2
    for item in (_HOUSING if record_type == "housing" else _PERSON).split():
        name, width = item.rstrip("#").split(":")
        fields.append((name, start, int(width), item.endswith("#")))
        start += int(width)
    return fields


def _published(record_type: str, *required: str) -> list[Column]:
    """One typed column per field; the reserved blank ``filler`` is checked by the loader and not stored."""
    return [Column(name, Integer if number else Text, nullable=name not in required) for name, _, _, number in layout(record_type) if name not in ("filler", "state")]


def _keys(third: Column) -> list[Column]:
    return [
        Column("survey_year", SmallInteger, primary_key=True, autoincrement=False),
        Column("state", Text, primary_key=True),
        third,
        Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    ]


fact_acs_test_county_housing = Table(
    "acs_test_county_housing",
    SQLModel.metadata,
    *_keys(Column("record_number", Integer, nullable=False)),
    *[column if column.name != "serialno" else Column("serialno", Text, primary_key=True) for column in _published("housing", "puma", "houswgt")],
    schema="fact",
    comment="1996-1998 test counties only, never the nation: one row per home or group-quarters place",
)

fact_acs_test_county_person = Table(
    "acs_test_county_person",
    SQLModel.metadata,
    *_keys(Column("record_number", Integer, primary_key=True, autoincrement=False)),
    *_published("person", "serialno", "pwgt"),
    ForeignKeyConstraint(
        ["survey_year", "state", "serialno"], [f"fact.acs_test_county_housing.{c}" for c in ("survey_year", "state", "serialno")],
        name="acs_test_county_person_home_fkey", ondelete="CASCADE",
    ),
    Index("acs_test_county_person_home_idx", "survey_year", "state", "serialno"),
    schema="fact",
    comment="1996-1998 test counties only, never the nation: one row per person; state is taken from the person's home",
)
