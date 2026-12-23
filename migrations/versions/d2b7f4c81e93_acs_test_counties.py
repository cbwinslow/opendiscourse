"""American Community Survey test counties, 1996-1998: homes and people in tables apart from the national ones.

Revision ID: d2b7f4c81e93
Revises: c5a9e2d7f418
"""

from __future__ import annotations

from alembic import op

revision = "d2b7f4c81e93"
down_revision = "c5a9e2d7f418"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the two tables; every published field has its own column."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.acs_test_county_housing (
            survey_year smallint NOT NULL, state text NOT NULL, record_number integer NOT NULL,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            "serialno" text NOT NULL, "division" text, "puma" text NOT NULL, "adjust98" integer, "msapmsa" text, "houswgt"
            integer NOT NULL, "persons" integer, "gqinst" text, "units" text, "rooms" text, "tenure" text, "acres" text,
            "commuse" text, "value" text, "rent" text, "meals" text, "vacancy1" text, "vacancy2" text, "vacancy3" text,
            "vacancy4" text, "lenthres" text, "bedrooms" text, "plumbing" text, "kitchen" text, "telephon" text, "vehicles"
            text, "fuelheat" text, "water" text, "sewage" text, "aircond" text, "cntheat" text, "decbuilt" text, "condo" text,
            "agsales" text, "eleccost" integer, "gascost" integer, "watrcost" integer, "fuelcost" integer, "schlfood" text,
            "heatcool" text, "foodstmp" integer, "rentsub" text, "pubhous" text, "rtaxamt" text, "insamt" integer, "mortgag"
            text, "mortgag3" integer, "taxincl" text, "insincl" text, "mortgag2" text, "mortamt2" integer, "condofee" integer,
            "moblhome" integer, "rgrent" integer, "rgrapi" text, "rownrcst" integer, "rnsmocpi" integer, "rrentunt" text,
            "rvalunt" text, "rfaminc" integer, "rhhinc" integer, "rwrkrlyr" text, "rhhlang" text, "rlingiso" text, "rhhfamtp"
            text, "rnoc" integer, "rfampers" integer, "rrelchl" integer, "rnonrel" text, "r18undr" text, "r60over" text,
            "r65over" text, "rsubfam" text, "aunits" text, "arooms" text, "atenure" text, "aacres" text, "acommuse" text,
            "avalue" text, "arent" text, "ameals" text, "avacncy2" text, "avacncy3" text, "avacncy4" text, "alnthres" text,
            "abedroom" text, "aplumbng" text, "akitchen" text, "aphone" text, "avehicle" text, "afuel" text, "awater" text,
            "asewer" text, "aaircond" text, "acntheat" text, "adecbilt" text, "aagsales" text, "aeleccst" text, "agascst" text,
            "awatrcst" text, "afuelcst" text, "aschlfod" text, "aheatcol" text, "afoodstm" text, "arentsub" text, "apubhous"
            text, "ataxamt" text, "ainsamt" text, "amortg" text, "amortg3" text, "ataxincl" text, "ainsincl" text, "amortg2"
            text, "amrtamt2" text, "acndofee" text, "amoblhme" text,
            CONSTRAINT acs_test_county_housing_pkey PRIMARY KEY (survey_year, state, serialno)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.acs_test_county_person (
            survey_year smallint NOT NULL, state text NOT NULL, record_number integer NOT NULL,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            "serialno" text NOT NULL, "relat" text, "sex" text, "race" text, "multrace" text, "age" integer, "marital" text,
            "pwgt" integer NOT NULL, "remplpar" text, "rpob" text, "rspouse" text, "rownchl" text, "ragechl" text, "rrelchl"
            text, "subfamn" text, "subfamr" text, "hispanic" text, "poverty" integer, "pob" text, "citizen" text, "immigr"
            text, "school" text, "yearsch" text, "ancstry" text, "mobility" text, "migstate" text, "migcty" text, "rmigstct"
            text, "rmigmtro" text, "lang1" text, "lang2" text, "english" text, "military" text, "rvetser" text, "aug90" text,
            "sept80" text, "may75" text, "vietnam" text, "feb55" text, "korea" text, "wwii" text, "othrser" text, "yrsser"
            integer, "visndif" text, "heardif" text, "walkdif" text, "goutdif" text, "workdif" text, "fertil" integer, "rlabor"
            text, "worklwk" text, "hourlwk" integer, "powstate" text, "powcty" text, "means" text, "riders" text, "depart"
            text, "travtime" integer, "layoff" text, "tmpabsnt" text, "looking" text, "avail" text, "lastwrk" text, "industry"
            text, "occup" text, "class" text, "weeklyr" integer, "hourlyr" integer, "rearning" integer, "rpincome" integer,
            "income1" integer, "income2" integer, "income3" integer, "income4" integer, "income5" integer, "income6" integer,
            "income7" integer, "arelat" text, "asex" text, "arace" text, "aage" text, "amarital" text, "ahispan" text,
            "abirthpl" text, "acitizen" text, "aimmigr" text, "aschool" text, "ayearsch" text, "aancstry" text, "amoblty" text,
            "amigst" text, "amigcty" text, "alang1" text, "alang2" text, "aenglish" text, "avetser" text, "aservper" text,
            "ayrsser" text, "avisndif" text, "aheardif" text, "awalkdif" text, "agoutdif" text, "aworkdif" text, "afertil"
            text, "alabor" text, "ahourlwk" text, "apowst" text, "apowcty" text, "ameans" text, "ariders" text, "adepart" text,
            "atravtme" text, "alstwrk" text, "aindustr" text, "aoccup" text, "aclass" text, "aweeklyr" text, "ahourlyr" text,
            "aincome1" text, "aincome2" text, "aincome3" text, "aincome4" text, "aincome5" text, "aincome6" text, "aincome7"
            text,
            CONSTRAINT acs_test_county_person_pkey PRIMARY KEY (survey_year, state, record_number),
            CONSTRAINT acs_test_county_person_home_fkey FOREIGN KEY (survey_year, state, serialno)
                REFERENCES fact.acs_test_county_housing (survey_year, state, serialno) ON DELETE CASCADE
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS acs_test_county_person_home_idx ON fact.acs_test_county_person (survey_year, state, serialno)")
    op.execute("COMMENT ON TABLE fact.acs_test_county_housing IS '1996-1998 test counties only, never the nation: one row per home or group-quarters place'")
    op.execute("COMMENT ON TABLE fact.acs_test_county_person IS '1996-1998 test counties only, never the nation: one row per person; state is taken from the person''s home'")


def downgrade() -> None:
    """Remove both tables."""
    op.execute("DROP TABLE IF EXISTS fact.acs_test_county_person")
    op.execute("DROP TABLE IF EXISTS fact.acs_test_county_housing")
