"""Typed tables for the Census survey records (ACS public use microdata), one row per person or home.

Column names are the publisher's, in lower case. Amounts, counts, weights and the inflation factors are
numbers; everything else is a code and stays text exactly as printed. ``ingestion.survey_records`` loads them.
"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    Table,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel


def _names(words: str) -> list[str]:
    """Split a block of column names."""
    return words.split()


HOUSING_INTEGER = _names("""
    adjust insp mhp fincp grntp hincp smocp adjhsg adjinc valp taxamt
""")
HOUSING_SMALLINT = _names("""
    wgtp np conp elep fulp gasp mrgp rntp smp watp grpip noc npf nrc ocpip bdsp rmsp hhldragep
""")
HOUSING_TEXT = _names("""
    rt cmsa division msa puma region st type acr ags bds bld bus hca hfl kit lun mhx mrgi mrgt mrgx php plm rms rnt8
    rntm rnts tel ten vacs val veh ybl fes fparc fsp hhl hht hupac lngi mv psf r18 r65 smx srnt sval taxp wif wkexrel
    facrp fagsp fbdsp fbldp fbusp fconp felep ffsp ffulp fgasp fhcap fhflp finsp fkitp flunp fmhp fmhxp fmrgip fmrgp
    fmrgtp fmrgxp fmvyp fphpp fplmp frmsp frnt8p frntmp frntp frntsp fsmp fsmxhp fsmxsp ftaxp ftelp ftenp fvacsp fvalp
    fvehp fwatp fyblp msacmsa pmsa fs hugcl hupaoc huparc npp nr partner r60 resmode workstat bath refr rwat sink stov
    toil multg fbathp fmvp frefrp frwatp fsinkp fstovp ftoilp ffincp fgrntp fhincp fsmocp access broadbnd compothx
    dialup dsl fiberop handheld laptop modem othsvcex rwatpr satellite ssmc faccessp fbroadbndp fcompothxp fdialupp
    fdslp ffiberopp fhandheldp flaptopp fmodemp fothsvcexp frwatprp fsatellitep fplmprp hotwat plmprp fhotwatp hispeed
    smartphone tablet hhlanp fhispeedp fsmartphonp ftabletp elefp fulfp gasfp watfp cplt hht2 typehugq accessinet
    vacdur vacoth yrblt hhldrhisp hhldrrac1p fvacdurp fvacothp fyrbltp state
""")
PERSON_INTEGER = _names("""
    adjust intp oip pap retp semp ssip ssp wagp pernp pincp adjinc
""")
PERSON_SMALLINT = _names("""
    pwgtp agep jwmn jwrip wkhp yoep povpip jwmnp citwp marhyp wkwn
""")
PERSON_TEXT = _names("""
    rt puma cit cow ddrs deye dout dphy drem dwrk eng fer gcl gcm gcr jwtr lanx mar mig mil mily mlpa mlpb mlpc mlpd
    mlpe mlpf mlpg mlph mlpi nwab nwav nwla nwlk nwre rel sch schg schl sex wkl wkw uwrk anc anc1p anc2p ds esp esr
    hisp indp jwdp lanp migsp msp naicsp oc occp paoc pobp powsp rac1p rac2p rac3p racaian racasn racblk racnhpi
    racnum racsor racwht rc sfn sfr socp vps fagep fancp fcitp fcowp fddrsp fdeyep fdoutp fdphyp fdremp fdwrkp fengp
    fesrp fferp fgclp fgcmp fgcrp fhisp findp fintp fjwdp fjwmnp fjwrip fjwtrp flanp flanxp fmarp fmigp fmigsp fmilpp
    fmilsp fmilyp foccp foip fpap fpobp fpowsp fracp frelp fretp fschgp fschlp fschp fsemp fsexp fssip fssp fwagp
    fwkhp fwklp fwkwp fyoep mlpj mlpk oldspord st decade drivesp jwap migpuma nativity powpuma qtrbir waob nop dear
    drat dratx hins1 hins2 hins3 hins4 hins5 hins6 hins7 marhd marhm marht marhw dis hicov privcov pubcov fcitwp
    fdearp fdratp fdratxp fhins1p fhins2p fhins3p fhins4p fhins5p fhins6p fhins7p fmarhdp fmarhmp fmarhtp fmarhwp
    fmarhyp wrk fod1p fod2p sciengp sciengrlp ffodp fhins3c fhins4c fhins5c fwrkp relp fdisp fpernp fpincp fprivcovp
    fpubcovp racnh racpi sspa mlpcd mlpfg fhicovp division region himrks jwtrns relshipp fhimrksp fjwtrnsp frelshipp
    fwkwnp mlpik state mlphj vpsp
""")
WEIGHT_COPIES = range(1, 81)
RECORD_TYPES = ("housing", "person")
FIRST_YEAR, LAST_YEAR = 2000, 2030


def value_columns(record_type: str) -> dict[str, str]:
    """Published columns and their database types, widest first so rows carry no padding; the key columns are not included."""
    housing = record_type == "housing"
    whole, small, codes = (HOUSING_INTEGER, HOUSING_SMALLINT, HOUSING_TEXT) if housing else (PERSON_INTEGER, PERSON_SMALLINT, PERSON_TEXT)
    weight = "wgtp" if housing else "pwgtp"
    return (
        dict.fromkeys(whole, "integer") | dict.fromkeys(small, "smallint")
        | {f"{weight}{n}": "smallint" for n in WEIGHT_COPIES} | dict.fromkeys(codes, "text")
    )


def key_columns(record_type: str) -> tuple[str, ...]:
    """What identifies one record within a survey year."""
    return ("serialno",) if record_type == "housing" else ("serialno", "sporder")


_TYPES = {"integer": Integer, "smallint": SmallInteger, "text": Text}


def _records(record_type: str) -> Table:
    keys = [Column("serialno", Text, primary_key=True)]
    if record_type == "person":
        keys.append(Column("sporder", SmallInteger, primary_key=True))
    return Table(
        f"acs_pums_{record_type}",
        SQLModel.metadata,
        Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
        Column("survey_year", SmallInteger, primary_key=True),
        *keys,
        *(Column(name, _TYPES[kind]) for name, kind in value_columns(record_type).items()),
        schema="fact",
        postgresql_partition_by="LIST (survey_year)",
    )


fact_acs_pums_housing = _records("housing")
fact_acs_pums_person = _records("person")

#: One row per loaded CSV: how many records it holds and which weights it carries.
fact_acs_pums_file = Table(
    "acs_pums_file",
    SQLModel.metadata,
    Column("survey_year", SmallInteger, primary_key=True),
    Column("source_member", Text, primary_key=True),
    Column("record_type", Text, nullable=False),
    Column("weight_basis", Text, nullable=False),
    Column("record_count", BigInteger, nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("record_type IN ('housing', 'person')", name="acs_pums_file_record_type_check"),
    CheckConstraint("weight_basis IN ('one_year', 'one_year_experimental', 'five_year')", name="acs_pums_file_weight_basis_check"),
    schema="fact",
)

#: One row per column of each CSV: tells "not asked that year" from "blank", and how numbers were printed.
fact_acs_pums_column = Table(
    "acs_pums_column",
    SQLModel.metadata,
    Column("survey_year", SmallInteger, primary_key=True),
    Column("source_member", Text, primary_key=True),
    Column("column_name", Text, primary_key=True),
    Column("published_name", Text, nullable=False),
    Column("position", SmallInteger, nullable=False),
    Column("filled_count", BigInteger, nullable=False),
    Column("space_blank_count", BigInteger, nullable=False),
    Column("zero_padded", Boolean, nullable=False),
    Column("min_width", SmallInteger),
    Column("max_width", SmallInteger),
    schema="fact",
)

#: The publisher's own totals for these files, by state, used to check every load.
fact_acs_pums_control_total = Table(
    "acs_pums_control_total",
    SQLModel.metadata,
    Column("survey_year", SmallInteger, primary_key=True),
    Column("state_fips", Text, primary_key=True),
    Column("characteristic", Text, primary_key=True),
    Column("state_name", Text, nullable=False),
    Column("estimate", BigInteger, nullable=False),
    Column("standard_error", BigInteger),
    Column("margin_of_error", BigInteger),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    schema="fact",
)
