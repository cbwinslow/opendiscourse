"""Census survey records as typed tables: ``fact.acs_pums_person`` and ``fact.acs_pums_housing``.

One partition per survey year, plus the loaded files, their columns and the publisher's control totals.
The column lists are frozen here on purpose; a later change gets its own revision.

Revision ID: b3f8d1a6e247
Revises: e7a2d5c9b364
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b3f8d1a6e247"
down_revision: str | Sequence[str] | None = "e7a2d5c9b364"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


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
TABLES = ("acs_pums_control_total", "acs_pums_column", "acs_pums_file", "acs_pums_person", "acs_pums_housing")


def _records(table: str, key: str, whole: list[str], small: list[str], weight: str, codes: list[str]) -> None:
    columns = [f"{c} integer" for c in whole] + [f"{c} smallint" for c in small]
    columns += [f"{weight}{n} smallint" for n in range(1, 81)] + [f"{c} text" for c in codes]
    person = "sporder smallint NOT NULL," if "sporder" in key else ""
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS fact.{table} (
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            survey_year smallint NOT NULL,
            serialno text NOT NULL,
            {person}
            {", ".join(columns)},
            CONSTRAINT {table}_pkey PRIMARY KEY (survey_year, {key})
        ) PARTITION BY LIST (survey_year)
        """
    )
    for year in range(2000, 2031):
        op.execute(f"CREATE TABLE IF NOT EXISTS fact.{table}_{year} PARTITION OF fact.{table} FOR VALUES IN ({year})")


AGES = ((0, 4), (5, 9), (10, 14), (15, 19), (20, 24), (25, 34), (35, 44), (45, 54), (55, 59), (60, 64), (65, 74), (75, 84), (85, None))


def _comparison() -> None:
    """A view beside each published total: the same figure added up from the loaded records.

    Person files name no state before 2005, so those people take it from their home.
    """
    people = [("Total population", "true"), ("Total males", "sex = '1'"), ("Total females", "sex = '2'")]
    people += [(f"Age {a}-{b}" if b else f"Age {a} and over", f"agep BETWEEN {a} AND {b}" if b else f"agep >= {a}") for a, b in AGES]
    homes = [("Total housing units", "true"), ("Owned with a mortgage", "ten = '1'"), ("Owned free and clear", "ten = '2'"),
             ("Rented for cash", "ten = '3'"), ("No cash rent", "ten = '4'")]

    from_home = (
        "(SELECT p.*, coalesce(p.state, p.st, h.state, h.st) AS state_fips FROM fact.acs_pums_person p LEFT JOIN fact.acs_pums_housing h "
        "ON p.state IS NULL AND p.st IS NULL AND h.survey_year = p.survey_year AND h.serialno = p.serialno)"
    )
    homes_by_state = "(SELECT h.*, coalesce(h.state, h.st) AS state_fips FROM fact.acs_pums_housing h)"

    def added(records: str, weight: str, figures: list[tuple[str, str]]) -> str:
        sums = ", ".join(f"sum({weight}) FILTER (WHERE {rule}) AS v{n}" for n, (_, rule) in enumerate(figures))
        pairs = ", ".join(f"('{label}', v{n})" for n, (label, _) in enumerate(figures))
        return (
            "SELECT t.survey_year, t.state_fips, figure.label, figure.total FROM "
            f"(SELECT survey_year, state_fips, {sums} FROM {records} r GROUP BY 1, 2) t "
            f"CROSS JOIN LATERAL (VALUES {pairs}) figure (label, total)"
        )

    op.execute(
        f"""
        CREATE OR REPLACE VIEW fact.acs_pums_control_comparison AS
        SELECT c.survey_year, c.state_fips, c.characteristic, c.estimate AS published, coalesce(sum(h.total), 0)::bigint AS held
        FROM fact.acs_pums_control_total c
        JOIN ({added(from_home, "pwgtp", people)} UNION ALL {added(homes_by_state, "wgtp", homes)}) h
          ON h.survey_year = c.survey_year AND h.label = regexp_replace(c.characteristic, ' [(].*$', '')
         AND (h.state_fips = c.state_fips OR (c.state_fips = '00' AND h.state_fips <> '72'))
        GROUP BY c.survey_year, c.state_fips, c.characteristic, c.estimate
        """
    )


def upgrade() -> None:
    """Create the two record tables with yearly partitions and their three companion tables."""
    _records("acs_pums_housing", "serialno", HOUSING_INTEGER, HOUSING_SMALLINT, "wgtp", HOUSING_TEXT)
    _records("acs_pums_person", "serialno, sporder", PERSON_INTEGER, PERSON_SMALLINT, "pwgtp", PERSON_TEXT)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.acs_pums_file (
            survey_year smallint NOT NULL,
            source_member text NOT NULL,
            record_type text NOT NULL,
            weight_basis text NOT NULL,
            record_count bigint NOT NULL,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            loaded_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT acs_pums_file_pkey PRIMARY KEY (survey_year, source_member),
            CONSTRAINT acs_pums_file_record_type_check CHECK (record_type IN ('housing', 'person')),
            CONSTRAINT acs_pums_file_weight_basis_check CHECK (weight_basis IN ('one_year', 'one_year_experimental', 'five_year'))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.acs_pums_column (
            survey_year smallint NOT NULL,
            source_member text NOT NULL,
            column_name text NOT NULL,
            published_name text NOT NULL,
            position smallint NOT NULL,
            filled_count bigint NOT NULL,
            space_blank_count bigint NOT NULL,
            zero_padded boolean NOT NULL,
            min_width smallint,
            max_width smallint,
            CONSTRAINT acs_pums_column_pkey PRIMARY KEY (survey_year, source_member, column_name)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.acs_pums_control_total (
            survey_year smallint NOT NULL,
            state_fips text NOT NULL,
            characteristic text NOT NULL,
            state_name text NOT NULL,
            estimate bigint NOT NULL,
            standard_error bigint,
            margin_of_error bigint,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            CONSTRAINT acs_pums_control_total_pkey PRIMARY KEY (survey_year, state_fips, characteristic)
        )
        """
    )
    _comparison()


def downgrade() -> None:
    """Drop the tables; every row can be loaded again from the retained files."""
    op.execute("DROP VIEW IF EXISTS fact.acs_pums_control_comparison")
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
