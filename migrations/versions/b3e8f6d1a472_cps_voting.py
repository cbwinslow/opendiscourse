"""Census voting and registration survey: every surveyed person since 2010 and their weights.

Revision ID: b3e8f6d1a472
Revises: a7d2e5b9c316
"""

from __future__ import annotations

from alembic import op

revision = "b3e8f6d1a472"
down_revision = "a7d2e5b9c316"
branch_labels = None
depends_on = None

TABLES = ("cps_voting_weight", "cps_voting_person")

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.cps_voting_person (file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL, hrhhid
    TEXT NOT NULL, hrmonth SMALLINT, hryear4 SMALLINT, hurespli SMALLINT, hufinal SMALLINT, huspnish SMALLINT, hetenure SMALLINT, hehousut
    SMALLINT, hetelhhd SMALLINT, hetelavl SMALLINT, hephoneo SMALLINT, hefaminc SMALLINT, hutypea SMALLINT, hutypb SMALLINT, hutypc SMALLINT,
    hwhhwgt NUMERIC(10, 4), hrintsta SMALLINT, hrnumhou SMALLINT, hrhtype SMALLINT, hrmis SMALLINT, huinttyp SMALLINT, huprscnt SMALLINT,
    hrlonglk SMALLINT, hrhhid2 TEXT NOT NULL, hwhhwtln SMALLINT, hubus SMALLINT, hubusl1 SMALLINT, hubusl2 SMALLINT, hubusl3 SMALLINT, hubusl4
    SMALLINT, gereg SMALLINT, gediv SMALLINT, gestcen SMALLINT, gestfips SMALLINT, gtcbsa INTEGER, gtco SMALLINT, gtcbsast SMALLINT, gtmetsta
    SMALLINT, gtindvpc SMALLINT, gtcbsasz SMALLINT, gtcsa SMALLINT, proldrrp SMALLINT, pupelig SMALLINT, perrp SMALLINT, peparent SMALLINT,
    peage SMALLINT, prtage SMALLINT, prtfage SMALLINT, pemaritl SMALLINT, pespouse SMALLINT, pesex SMALLINT, peafever SMALLINT, peafnow
    SMALLINT, peeduca SMALLINT, ptdtrace SMALLINT, prdthsp SMALLINT, puchinhh SMALLINT, pulineno SMALLINT, prfamnum SMALLINT, prfamrel SMALLINT,
    prfamtyp SMALLINT, pehspnon SMALLINT, prmarsta SMALLINT, prpertyp SMALLINT, penatvty SMALLINT, pemntvty SMALLINT, pefntvty SMALLINT,
    prcitshp SMALLINT, prcitflg SMALLINT, prinusyr SMALLINT, puslfprx SMALLINT, pemlr SMALLINT, puwk SMALLINT, pubus1 SMALLINT, pubus2ot
    SMALLINT, pubusck1 SMALLINT, pubusck2 SMALLINT, pubusck3 SMALLINT, pubusck4 SMALLINT, puretot SMALLINT, pudis SMALLINT, peret1 SMALLINT,
    pudis1 SMALLINT, pudis2 SMALLINT, puabsot SMALLINT, pulay SMALLINT, peabsrsn SMALLINT, peabspdo SMALLINT, pemjot SMALLINT, pemjnum SMALLINT,
    pehrusl1 SMALLINT, pehrusl2 SMALLINT, pehrftpt SMALLINT, pehruslt SMALLINT, pehrwant SMALLINT, pehrrsn1 SMALLINT, pehrrsn2 SMALLINT,
    pehrrsn3 SMALLINT, puhroff1 SMALLINT, puhroff2 SMALLINT, puhrot1 SMALLINT, puhrot2 SMALLINT, pehract1 SMALLINT, pehract2 SMALLINT, pehractt
    SMALLINT, pehravl SMALLINT, pttlwk SMALLINT, pttlwkhr SMALLINT, puhrck1 SMALLINT, puhrck2 SMALLINT, puhrck3 SMALLINT, puhrck4 SMALLINT,
    puhrck5 SMALLINT, puhrck6 SMALLINT, puhrck7 SMALLINT, puhrck12 SMALLINT, pulaydt SMALLINT, pulay6m SMALLINT, pelayavl SMALLINT, pulayavr
    SMALLINT, pelaylk SMALLINT, pelaydur SMALLINT, pelayfto SMALLINT, pulayck1 SMALLINT, pulayck2 SMALLINT, pulayck3 SMALLINT, pulk SMALLINT,
    pelkm1 SMALLINT, pulkm2 SMALLINT, pulkm3 SMALLINT, pulkm4 SMALLINT, pulkm5 SMALLINT, pulkm6 SMALLINT, pulkdk1 SMALLINT, pulkdk2 SMALLINT,
    pulkdk3 SMALLINT, pulkdk4 SMALLINT, pulkdk5 SMALLINT, pulkdk6 SMALLINT, pulkps1 SMALLINT, pulkps2 SMALLINT, pulkps3 SMALLINT, pulkps4
    SMALLINT, pulkps5 SMALLINT, pulkps6 SMALLINT, pelkavl SMALLINT, pulkavr SMALLINT, pelkll1o SMALLINT, pelkll2o SMALLINT, pelklwo SMALLINT,
    pelkdur SMALLINT, pelkfto SMALLINT, pedwwnto SMALLINT, pedwrsn SMALLINT, pedwlko SMALLINT, pedwwk SMALLINT, pedw4wk SMALLINT, pedwlkwk
    SMALLINT, pedwavl SMALLINT, pedwavr SMALLINT, pudwck1 SMALLINT, pudwck2 SMALLINT, pudwck3 SMALLINT, pudwck4 SMALLINT, pudwck5 SMALLINT,
    pejhwko SMALLINT, pujhdp1o SMALLINT, pejhrsn SMALLINT, pejhwant SMALLINT, pujhck1 SMALLINT, pujhck2 SMALLINT, prabsrea SMALLINT, prcivlf
    SMALLINT, prdisc SMALLINT, premphrs SMALLINT, prempnot SMALLINT, prexplf SMALLINT, prftlf SMALLINT, prhrusl SMALLINT, prjobsea SMALLINT,
    prpthrs SMALLINT, prptrea SMALLINT, prunedur SMALLINT, pruntype SMALLINT, prwksch SMALLINT, prwkstat SMALLINT, prwntjob SMALLINT, pujhck3
    SMALLINT, pujhck4 SMALLINT, pujhck5 SMALLINT, puiodp1 SMALLINT, puiodp2 SMALLINT, puiodp3 SMALLINT, peio1cow SMALLINT, puio1mfg SMALLINT,
    peio2cow SMALLINT, puio2mfg SMALLINT, puiock1 SMALLINT, puiock2 SMALLINT, puiock3 SMALLINT, prioelg SMALLINT, pragna SMALLINT, prcow1
    SMALLINT, prcow2 SMALLINT, prcowpg SMALLINT, prdtcow1 SMALLINT, prdtcow2 SMALLINT, prdtind1 SMALLINT, prdtind2 SMALLINT, prdtocc1 SMALLINT,
    prdtocc2 SMALLINT, premp SMALLINT, prmjind1 SMALLINT, prmjind2 SMALLINT, prmjocc1 SMALLINT, prmjocc2 SMALLINT, prmjocgr SMALLINT, prnagpws
    SMALLINT, prnagws SMALLINT, prsjmj SMALLINT, prerelg SMALLINT, peernuot SMALLINT, peernper SMALLINT, peernrt SMALLINT, peernhry SMALLINT,
    pternh1c NUMERIC(4, 2), puernh1c NUMERIC(4, 2), peernh2 NUMERIC(4, 2), pternh2 NUMERIC(4, 2), peernh1o NUMERIC(4, 2), pternh1o NUMERIC(4,
    2), prernhly NUMERIC(4, 2), pternhly NUMERIC(4, 2), pthr SMALLINT, peernhro SMALLINT, prernwa NUMERIC(8, 2), pternwa NUMERIC(8, 2), ptwk
    SMALLINT, prernmin SMALLINT, peern NUMERIC(8, 2), ptern NUMERIC(8, 2), ptern2 NUMERIC(8, 2), puern2 NUMERIC(8, 2), ptot SMALLINT, peernwkp
    SMALLINT, peernlab SMALLINT, peerncov SMALLINT, penlfjh SMALLINT, penlfret SMALLINT, penlfact SMALLINT, punlfck1 SMALLINT, punlfck2
    SMALLINT, peschenr SMALLINT, peschft SMALLINT, peschlvl SMALLINT, prnlfsch SMALLINT, pwfmwgt NUMERIC(10, 4), pwlgwgt NUMERIC(10, 4), pworwgt
    NUMERIC(10, 4), pwsswgt NUMERIC(10, 4), pwvetwgt NUMERIC(10, 4), prchld SMALLINT, prnmchld SMALLINT, pxpdemp1 SMALLINT, prwernal SMALLINT,
    prhernal SMALLINT, hxtenure SMALLINT, hxhousut SMALLINT, hxtelhhd SMALLINT, hxtelavl SMALLINT, hxphoneo SMALLINT, pxinusyr SMALLINT, pxrrp
    SMALLINT, pxparent SMALLINT, pxage SMALLINT, pxmaritl SMALLINT, pxspouse SMALLINT, pxsex SMALLINT, pxafwhn1 SMALLINT, pxafnow SMALLINT,
    pxeduca SMALLINT, pxrace1 SMALLINT, pxnatvty SMALLINT, pxmntvty SMALLINT, pxfntvty SMALLINT, pxnmemp1 SMALLINT, pxhspnon SMALLINT, pxmlr
    SMALLINT, pxret1 SMALLINT, pxabsrsn SMALLINT, pxabspdo SMALLINT, pxmjot SMALLINT, pxmjnum SMALLINT, pxhrusl1 SMALLINT, pxhrusl2 SMALLINT,
    pxhrftpt SMALLINT, pxhruslt SMALLINT, pxhrwant SMALLINT, pxhrrsn1 SMALLINT, pxhrrsn2 SMALLINT, pxhract1 SMALLINT, pxhract2 SMALLINT,
    pxhractt SMALLINT, pxhrrsn3 SMALLINT, pxhravl SMALLINT, pxlayavl SMALLINT, pxlaylk SMALLINT, pxlaydur SMALLINT, pxlayfto SMALLINT, pxlkm1
    SMALLINT, pxlkavl SMALLINT, pxlkll1o SMALLINT, pxlkll2o SMALLINT, pxlklwo SMALLINT, pxlkdur SMALLINT, pxlkfto SMALLINT, pxdwwnto SMALLINT,
    pxdwrsn SMALLINT, pxdwlko SMALLINT, pxdwwk SMALLINT, pxdw4wk SMALLINT, pxdwlkwk SMALLINT, pxdwavl SMALLINT, pxdwavr SMALLINT, pxjhwko
    SMALLINT, pxjhrsn SMALLINT, pxjhwant SMALLINT, pxio1cow SMALLINT, pxio1icd SMALLINT, pxio1ocd SMALLINT, pxio2cow SMALLINT, pxio2icd
    SMALLINT, pxio2ocd SMALLINT, pxernuot SMALLINT, pxernper SMALLINT, pxernh1o SMALLINT, pxernhro SMALLINT, pxern SMALLINT, pxpdemp2 SMALLINT,
    pxnmemp2 SMALLINT, pxernwkp SMALLINT, pxernrt SMALLINT, pxernhry SMALLINT, pxernh2 SMALLINT, pxernlab SMALLINT, pxerncov SMALLINT, pxnlfjh
    SMALLINT, pxnlfret SMALLINT, pxnlfact SMALLINT, pxschenr SMALLINT, pxschft SMALLINT, pxschlvl SMALLINT, qstnum INTEGER NOT NULL, occurnum
    SMALLINT NOT NULL, pedipged SMALLINT, pehgcomp SMALLINT, pecyc SMALLINT, pegrprof SMALLINT, pegr6cor SMALLINT, pems123 SMALLINT, pxdipged
    SMALLINT, pxhgcomp SMALLINT, pxcyc SMALLINT, pxgrprof SMALLINT, pxtlwk SMALLINT, pxgr6cor SMALLINT, pxtlwkhr SMALLINT, pxms123 SMALLINT,
    pwcmpwgt NUMERIC(10, 4), peio1icd SMALLINT, peio1ocd SMALLINT, ptio1ocd SMALLINT, peio2icd SMALLINT, peio2ocd SMALLINT, ptio2ocd SMALLINT,
    primind1 SMALLINT, primind2 SMALLINT, peafwhn1 SMALLINT, peafwhn2 SMALLINT, peafwhn3 SMALLINT, peafwhn4 SMALLINT, pxafever SMALLINT, pelndad
    SMALLINT, pepar2 SMALLINT, pelnmom SMALLINT, pepar1 SMALLINT, pedadtyp SMALLINT, pepar2typ SMALLINT, pemomtyp SMALLINT, pepar1typ SMALLINT,
    pecohab SMALLINT, pxlndad SMALLINT, pxpar2 SMALLINT, pxlnmom SMALLINT, pxpar1 SMALLINT, pxdadtyp SMALLINT, pxpar2typ SMALLINT, pxmomtyp
    SMALLINT, pxpar1typ SMALLINT, pxcohab SMALLINT, pedisear SMALLINT, pediseye SMALLINT, pedisrem SMALLINT, pedisphy SMALLINT, pedisdrs
    SMALLINT, pedisout SMALLINT, prdisflg SMALLINT, pxdisear SMALLINT, pxdiseye SMALLINT, pxdisrem SMALLINT, pxdisphy SMALLINT, pxdisdrs
    SMALLINT, pxdisout SMALLINT, hxfaminc SMALLINT, prdasian SMALLINT, pepdemp1 SMALLINT, ptnmemp1 SMALLINT, pepdemp2 SMALLINT, ptnmemp2
    SMALLINT, pecert1 SMALLINT, pecert2 SMALLINT, pecert3 SMALLINT, pxcert1 SMALLINT, pes1 SMALLINT, pxcert2 SMALLINT, pes2 SMALLINT, pxcert3
    SMALLINT, pes3 SMALLINT, pes4 SMALLINT, pes5 SMALLINT, pes6 SMALLINT, pes7 SMALLINT, pes8 SMALLINT, prs8 SMALLINT, pusck4 SMALLINT, prsupint
    SMALLINT, pesck4 SMALLINT, PRIMARY KEY (year, qstnum, occurnum), FOREIGN KEY(file_no) REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS cps_voting_person_file_idx ON fact.cps_voting_person USING brin (file_no)
    """,
    """
    CREATE TABLE IF NOT EXISTS fact.cps_voting_weight (file_no INTEGER NOT NULL, source_line INTEGER NOT NULL, year SMALLINT NOT NULL, qstnum
    INTEGER NOT NULL, occurnum SMALLINT NOT NULL, weights INTEGER[] NOT NULL, PRIMARY KEY (year, qstnum, occurnum), FOREIGN KEY(file_no)
    REFERENCES fact.statistics_file (file_no) )
    """,
    """
    CREATE INDEX IF NOT EXISTS cps_voting_weight_file_idx ON fact.cps_voting_weight USING brin (file_no)
    """,
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
