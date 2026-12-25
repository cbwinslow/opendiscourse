"""The joined county view: one row per county and year, missing figures stay missing, and the newest version of a figure is used."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research.db import connect

MODEL = Path(__file__).resolve().parents[1] / "dbt" / "models" / "marts" / "mart_county_year.sql"


@pytest.mark.db
def test_a_county_and_year_is_one_row_with_every_source_beside_the_others() -> None:
    select = re.sub(r"\{\{ source\('(\w+)', '(\w+)'\) \}\}", r"\1.\2", MODEL.read_text(encoding="utf-8"))
    assert "{{" not in select
    with cloned_database(), connect() as conn:
        conn.execute("SET session_replication_role = replica")  # the rows need no source file here
        conn.execute("INSERT INTO fact.regional_economy (file_no, source_line, table_name, line_code, geo_fips, geo_name, first_year, \"values\") VALUES "
                     "(1, 1, 'CAINC1', 1, '01001', 'Autauga, AL', 1995, '{100,110,NULL}'), (1, 2, 'CAINC1', 2, '01001', 'Autauga, AL', 1995, '{10,11,NULL}'),"
                     "(1, 3, 'CAINC1', 3, '01001', 'Autauga, AL', 1995, '{10,10,NULL}'), (1, 4, 'CAINC1', 2, '01000', 'Alabama', 1995, '{99,99,99}')")
        conn.execute("INSERT INTO fact.poverty_estimate (file_no, source_line, year, state_fips, county_fips, name, poor) VALUES "
                     "(1, 1, 1996, '01', '000', 'Alabama', 50), (1, 2, 2013, '01', '001', 'Autauga County', 3)")
        for version, uninsured in (("Original", 8), ("Updated", 9)):
            conn.execute("INSERT INTO fact.health_insurance_estimate (file_no, source_line, year, version, state_fips, county_fips, agecat, racecat, sexcat, iprcat, uninsured) "
                         "VALUES (1, 1, 2013, %s, '01', '001', 0, 0, 0, 0, %s)", (version, uninsured))
        for year, state, county in ((1995, "00", "001"), (1996, "96", "000"), (1996, "97", "000")):
            for direction, people in (("in", 7), ("out", 4)):
                conn.execute("INSERT INTO fact.county_migration (file_no, source_line, year, direction, state_fips, county_fips, other_state_fips, other_county_fips, part, withheld, "
                             "postal, name, people) VALUES (1, 1, %s, %s, '01', '001', %s, %s, 1, false, 'AL', 'x', %s)", (year, direction, state, county, people))
        for month, adjusted, rate in ((13, False, 5.2), (12, False, 4.9), (13, True, 9.9)):
            conn.execute("INSERT INTO fact.local_unemployment (area_code, seasonally_adjusted, year, month, unemployment_rate, unemployed) VALUES ('CN0100100000000', %s, 1996, %s, %s, 12)",
                         (adjusted, month, rate))
        rows = {(row["county_geoid"], row["year"]): row for row in conn.execute(select).fetchall()}  # type: ignore[arg-type]
        count = conn.execute(f"SELECT count(*) AS n FROM ({select}) v").fetchone()["n"]  # type: ignore[arg-type,index]
        conn.rollback()
    assert count == len(rows) == 3 and set(rows) == {("01001", 1995), ("01001", 1996), ("01001", 2013)}, "no states, no empty years, no repeats"
    first, second, last = (rows["01001", year] for year in (1995, 1996, 2013))
    assert (first["personal_income_thousands"], first["bea_population"], first["people_net"]) == (100, 10, 3)
    assert (second["personal_income_thousands"], second["people_in"], second["people_net"]) == (110, 7, 3), "groups of movers are not added up"
    assert (float(second["unemployment_rate"]), second["unemployed"], first["unemployment_rate"]) == (5.2, 12, None), "the yearly average, unadjusted"
    assert (last["poor"], last["uninsured_under_65"], last["name"]) == (3, 9, "Autauga County")
    assert last["jobs"] is None and last["homes_permitted"] is None and last["people_in"] is None
