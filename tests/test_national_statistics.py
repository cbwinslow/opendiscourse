"""National statistics: the published layouts, exact repeats, contradictions, replacement and failure leave nothing half done."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import Any
from uuid import uuid4
from zipfile import ZipFile

import pytest
from db_cluster import cloned_database

pytest.importorskip("openpyxl", reason="needs the ingest extra")
import openpyxl

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.files import DamagedFileError, Member, checksum
from opendiscourse_research.ingestion import county_income as income
from opendiscourse_research.ingestion import county_migration as migration
from opendiscourse_research.ingestion import jobs_and_wages as jobs
from opendiscourse_research.ingestion import national_statistics as ns
from opendiscourse_research.ingestion.census_files import STATE_FIPS, products
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.repositories.compression import clear_range


def rows(product: str, path: Path, name: str, year: int) -> list[tuple[str, dict[str, Any]]]:
    found = []
    for member in ns.published_members(path, name):
        if ns.STATISTICS[product].wanted(member.name):
            found += [(table, dict(zip(ns._columns(table)[2:], values, strict=True))) for _, (table, values) in ns.STATISTICS[product].read(member, year)]
    return found


def written(folder: Path, name: str, text: str) -> Path:
    path = folder / name
    path.write_text(text, encoding="latin-1", newline="")
    return path


def estimate(state: str, county: str, name: str, income: str = "50000", poor: str = "100") -> str:
    """One line in the publisher's fixed-width layout."""
    line = [" "] * 264
    for start, text in ((1, state.rjust(2)), (4, county.rjust(3)), (8, poor.rjust(8)), (35, "12.5".rjust(4)), (134, income.rjust(6)), (155, "."), (194, name), (240, "HI")):
        line[start - 1 : start - 1 + len(text)] = text
    return "".join(line) + "\n"


def test_a_poverty_line_is_read_by_position_and_a_dot_means_no_value(tmp_path: Path) -> None:
    path = written(tmp_path, "est93-hi.dat", estimate("15", "5", "Kalawao County"))
    [(table, row)] = rows("poverty_and_income", path, "est93-hi.dat", 1993)
    assert table == "poverty_estimate"
    assert (row["state_fips"], row["county_fips"], row["name"], row["postal"]) == ("15", "005", "Kalawao County", "HI")
    assert (row["poor"], row["poor_pct"], row["median_income"], row["poor_0_4"]) == (100, Decimal("12.5"), 50000, None)


@pytest.mark.parametrize(("year", "width", "starts"), [(1995, 35, (11, 47, 56, 65)), (1999, 65, (10, 76, 85, 94)), (2024, 72, (10, 83, 92, 101))])
def test_each_school_district_layout(tmp_path: Path, year: int, width: int, starts: tuple[int, ...]) -> None:
    line = [" "] * 130
    line[0:2], line[3 if year > 1995 else 4 : 8 if year > 1995 else 9] = "01", "00005"
    for start, text in zip(starts, ("Albertville City".ljust(width), "   19000", "    3500", "     900"), strict=True):
        line[start - 1 : start - 1 + len(text)] = text
    path = written(tmp_path, "d.txt", "".join(line) + "\n")
    [(table, row)] = rows("poverty_and_income", path, f"ussd{year % 100:02d}.txt", year)
    assert (table, *row.values()) == ("poverty_school_district", year, "01", "00005", "Albertville City", 19000, 3500, 900)


PERMIT_NUMBERS = ",".join(str(n) for n in range(1, 25))


def test_permits_keep_codes_and_an_unquoted_comma_in_a_name(tmp_path: Path) -> None:
    heading = (
        "Survey,State,6-Digit,County,Census Place,FIPS Place,FIPS MCD,,CSA,CBSA,Footnote,Central,Zip,Region,Division,Number of,,Place,,1-unit" + "," * 22 + "\n"
        "Date,Code,ID,Code,Code,Code,Code,Pop,Code,Code,Code,City,Code,Code,Code,Months Rep,,Name,Bldgs,Units,Value" + ",x" * 21 + "\n\n"
    )
    body = f"202599,1,2000,1,20,124,00000,2358,999,33860,,,36310,3,6,12,12,Bristol, TN,{PERMIT_NUMBERS}\r\n\x1a"
    with pytest.raises(DamagedFileError, match="unknown column"):
        rows("building_permits", written(tmp_path, "bad.txt", heading.replace("Zip", "Zap") + body), "so2025a.txt", 2025)
    [(_, row)] = rows("building_permits", written(tmp_path, "a.txt", heading + body), "so2025a.txt", 2025)
    assert (row["level"], row["state_fips"], row["county_fips"], row["permit_office_id"], row["name"]) == ("place", "01", "001", "002000", "Bristol, TN")
    assert (row["cbsa"], row["place_population"], row["footnote"]) == ("33860", 2358, None)
    assert (row["one_unit_buildings"], row["five_plus_units_value"], row["one_unit_buildings_reported"], row["five_plus_units_value_reported"]) == (1, 12, 13, 24)


def test_state_permit_totals_keep_their_own_codes(tmp_path: Path) -> None:
    text = "Survey,FIPS,Region,Division,State,,1-unit" + "," * 22 + "\nDate,State,Code,Code,Name,Bldgs,Units,Value" + ",x" * 21 + "\n\n"
    text += f"202599,01,3,6,Alabama,{PERMIT_NUMBERS}\n202599,R1,1,,Northeast Region,{PERMIT_NUMBERS}\n202599,US,,,United States,{PERMIT_NUMBERS}\n"
    found = [row for _, row in rows("building_permits", written(tmp_path, "s.txt", text), "st2025a.txt", 2025)]
    assert [(row["state_fips"], row["permit_office_id"], row["name"]) for row in found] == [
        ("01", "", "Alabama"), ("R1", "", "Northeast Region"), ("US", "", "United States")]
    with pytest.raises(DamagedFileError, match="survey date"):
        rows("building_permits", tmp_path / "s.txt", "st2024a.txt", 2024)


def test_health_insurance_starts_after_the_printed_notes(tmp_path: Path) -> None:
    names = "year,version,statefips,countyfips,geocat,agecat,racecat,sexcat,iprcat,NIPR,nipr_moe,NUI,nui_moe,NIC,nic_moe,PCTUI,pctui_moe,PCTIC,pctic_moe,PCTELIG,pctelig_moe,PCTLIIC,pctliic_moe,state_name,county_name,"
    line = "2024,        ,01,000,40,0,0,0,0,4000,0,400,20,3600,20,10.0,0.5,90.0,0.5,10.0,0.5,90.0,.,Alabama,,"
    with ZipFile(tmp_path / "s.zip", "w") as out:
        out.writestr("sahie_2024.csv", f"Notes, with commas\n\n{names}\n{line}\n")
    [(_, row)] = rows("health_insurance", tmp_path / "s.zip", "s.zip", 2024)
    assert (row["version"], row["people"], row["uninsured"], row["uninsured_pct"], row["insured_pct_all_incomes_moe"]) == ("", 4000, 400, Decimal("10.0"), None)


def test_the_2005_layout_counts_people_of_all_incomes(tmp_path: Path) -> None:
    text = "Data Structure\n @19 pop\nDatalines Follow:\n 1   0 40 0 0 0 1  3934606  1019921    30814   370697    24672  9.4  0.6\n"
    [(_, row)] = rows("health_insurance", written(tmp_path, "s.txt", text), "sahie-2005.txt", 2005)
    assert (row["state_fips"], row["county_fips"], row["iprcat"], row["people_all_incomes"], row["people"]) == ("01", "000", 1, 3934606, None)
    assert (row["insured"], row["uninsured"], row["uninsured_moe"], row["uninsured_pct"], row["uninsured_pct_all_incomes"]) == (1019921, 370697, 24672, None, Decimal("9.4"))
    with pytest.raises(DamagedFileError, match="announces the data"):
        rows("health_insurance", written(tmp_path, "t.txt", "no data"), "sahie-2005.txt", 2005)


def economy(*lines: str) -> str:
    return "GeoFIPS,GeoName,Region,TableName,LineCode,IndustryClassification,Description,Unit,2023,2024\n" + "".join(f"{line}\n" for line in lines) + '"Note: see the included footnote file."\n'


def test_regional_accounts_keep_the_mark_of_a_withheld_value(tmp_path: Path) -> None:
    with ZipFile(tmp_path / "C.zip", "w") as out:
        text = economy('" ""01001""","Autauga, AL",5,CAGDP1,1,...,"Real GDP ",Thousands of dollars,(D),12.5')
        out.writestr("CAGDP1__ALL_AREAS_2023_2024.csv", text)
        out.writestr("CAGDP1_AL_2023_2024.csv", text)
    line, row = rows("regional_economy", tmp_path / "C.zip", "C.zip", 2026)
    assert line == ("regional_economy_line", {"table_name": "CAGDP1", "line_code": 1, "industry_code": None, "description": "Real GDP", "unit": "Thousands of dollars"})
    assert (row[1]["geo_fips"], row[1]["first_year"], row[1]["values"], row[1]["notes"]) == ("01001", 2023, (None, Decimal("12.5")), ("(D)", None))
    with ZipFile(tmp_path / "bad.zip", "w") as out:
        out.writestr("CAGDP1__ALL_AREAS_2023_2024.csv", economy('"01001",A,5,CAGDP1,1,...,GDP,Dollars,,1'))
    with pytest.raises(DamagedFileError, match="not a number"):
        rows("regional_economy", tmp_path / "bad.zip", "bad.zip", 2026)


def test_house_price_workbook_and_master_file(tmp_path: Path) -> None:
    book = openpyxl.Workbook()
    for line in (["Title"], ["State", "County", "FIPS code", "Year", *ns._PRICE_VALUES, None], ["AL", "Autauga", "01001", 1986, None, 100, 95.45, 70.53, None], [None] * 9):
        book.active.append(line)
    book.save(tmp_path / "c.xlsx")
    [(_, row)] = rows("house_prices", tmp_path / "c.xlsx", "hpi_at_county.xlsx", 2026)
    assert tuple(row.values()) == ("county", "01001", 1986, "Autauga", "AL", None, 100, Decimal("95.45"), Decimal("70.53"))
    path = written(tmp_path, "m.csv", "hpi_type,hpi_flavor,frequency,level,place_name,place_id,yr,period,index_nsa,index_sa,rstderr,note\ntraditional,purchase-only,monthly,USA or Census Division,East,DV_ENC,1991,1,100.00,100.00,,\n")
    [(table, row)] = rows("house_prices", path, "hpi_master.csv", 2026)
    assert (table, row["area_code"], row["period"], row["index_nsa"], row["standard_error"], row["note"]) == ("house_price_period", "DV_ENC", 1, 100, None, None)


def test_a_repeat_is_dropped_a_new_name_is_reported_and_other_values_stop() -> None:
    keys = ns._Keys(("poverty_school_district",))
    first = (2024, "01", "00005", "Albertville", 1, 2, 3)
    assert keys.is_new("poverty_school_district", first, "a line 1")
    assert not keys.is_new("poverty_school_district", first, "b line 1")
    assert not keys.is_new("poverty_school_district", (*first[:3], "Albertville City", *first[4:]), "c line 1")
    assert (keys.repeats, keys.other_names) == (2, ["c line 1: Albertville City"])
    with pytest.raises(DamagedFileError, match="d line 1"):
        keys.is_new("poverty_school_district", (*first[:-1], 4), "d line 1")


Keep = Callable[..., None]


@pytest.fixture
def keep(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Keep]:
    """Registers a file as downloaded, the way ``download-census`` does."""
    monkeypatch.setattr(settings, "data_root", str(tmp_path))

    def register(product: str, year: int, name: str, text: str) -> None:
        version = uuid4()
        path = written(tmp_path, f"{version}{Path(name).suffix}", text)
        dataset, key = products()[product].dataset, f"{product}:{year}:x/{name}"
        with connect() as conn:
            conn.execute(
                """INSERT INTO ingest.artifact (artifact_id, dataset_id, artifact_key, artifact_version, remote_url, local_path, checksum_sha256, bytes_downloaded, metadata, status, downloaded_at)
                SELECT %s, %s, %s, coalesce(max(artifact_version), 0) + 1, 'https://example.gov/x', %s, %s, %s, %s, 'downloaded', now() FROM ingest.artifact WHERE dataset_id = %s AND artifact_key = %s""",
                (version, dataset, key, str(path), checksum(path), path.stat().st_size, json.dumps({"product": product, "year": year}), dataset, key))

    with cloned_database():
        sync_inventory()
        yield register


def load(product: str, year: int, **options: Any) -> dict[str, Any]:
    connector = ns.NationalStatisticsConnector(product, year, **options)
    run_connector(connector)
    return connector.result


def query(statement: str) -> list[tuple[Any, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(statement).fetchall()]


@pytest.mark.db
def test_a_year_loads_once_and_a_new_file_replaces_it(keep: Keep) -> None:
    states = sorted(STATE_FIPS)
    keep("poverty_and_income", 1998, "est98all.dat", "".join(estimate(s, "1", f"County {s}") for s in states))
    keep("poverty_and_income", 1998, "est98-al.dat", estimate(states[0], "1", f"County {states[0]}"))
    result = load("poverty_and_income", 1998)
    assert (result["rows"]["poverty_estimate"], result["repeated_rows_left_out"], result["every_value_matches_source"]) == (51, 1, True)
    assert load("poverty_and_income", 1998)["already_loaded"]
    before = query("SELECT max(file_no) FROM fact.statistics_file")
    keep("poverty_and_income", 1998, "est98all.dat", "".join(estimate(s, "1", f"County {s}", income="60000") for s in states[1:]) + estimate(states[0], "1", f"County {states[0]}"))
    load("poverty_and_income", 1998)
    assert query("SELECT count(*), max(median_income) FROM fact.poverty_estimate") == [(51, 60000)]
    assert query(f"SELECT count(*) FROM fact.statistics_file WHERE file_no <= {before[0][0]}") == [(0,)]


@pytest.mark.db
def test_a_missing_state_or_a_contradiction_leaves_the_loaded_year(keep: Keep) -> None:
    lines = [estimate(s, "1", f"County {s}") for s in sorted(STATE_FIPS)]
    keep("poverty_and_income", 1998, "est98all.dat", "".join(lines))
    load("poverty_and_income", 1998)
    loaded = query("SELECT * FROM fact.poverty_estimate ORDER BY state_fips")
    keep("poverty_and_income", 1998, "est98all.dat", "".join(lines[1:]))
    with pytest.raises(Exception, match="1 states missing: 01"):
        load("poverty_and_income", 1998)
    keep("poverty_and_income", 1998, "est98all.dat", "".join([*lines, estimate("01", "1", "County 01", income="1")]))
    with pytest.raises(Exception, match="already read with other values"):
        load("poverty_and_income", 1998)
    assert query("SELECT * FROM fact.poverty_estimate ORDER BY state_fips") == loaded


@pytest.mark.db
def test_a_new_release_replaces_the_whole_history_and_an_older_one_is_refused(keep: Keep, monkeypatch: pytest.MonkeyPatch) -> None:
    published = products()
    monkeypatch.setattr(ns, "products", lambda: {**published, "house_prices": type(published["house_prices"])(**{**vars(published["house_prices"]), "years": (2026, 2027), "folders": ({"files": ["annual/hpi_at_tract.csv", "monthly/hpi_master.csv"]},)})})
    tract = "tract,state_abbr,year,annual_change,hpi,hpi1990,hpi2000\n01001020100,AL,2024,1.5,{},,\n"
    master = "hpi_type,hpi_flavor,frequency,level,place_name,place_id,yr,period,index_nsa,index_sa,rstderr,note\ntraditional,all,quarterly,State,Alabama,AL,2024,1,100,,,\n"
    for year, price in ((2026, "110.25"), (2027, "111.00")):
        keep("house_prices", year, "hpi_at_tract.csv", tract.format(price))
        keep("house_prices", year, "hpi_master.csv", master)
        load("house_prices", year)
    assert query("SELECT hpi FROM fact.house_price_year") == [(Decimal("111.00"),)]
    with pytest.raises(Exception, match="2026 is older"):
        load("house_prices", 2026)


@pytest.mark.db
def test_files_are_fetched_when_none_are_held(keep: Keep) -> None:
    asked: list[tuple[str, int]] = []
    with pytest.raises(Exception, match="no poverty_and_income files for 1998 are held"):
        load("poverty_and_income", 1998, fetch=lambda product, year: asked.append((product, year)))
    assert asked == [("poverty_and_income", 1998)]
    with pytest.raises(ValueError, match="has no 1994 release"):
        ns.NationalStatisticsConnector("poverty_and_income", 1994)


@pytest.mark.db
def test_a_partly_downloaded_release_is_completed_or_refused(keep: Keep) -> None:
    keep("house_prices", 2026, "hpi_at_tract.csv", "tract,state_abbr,year,annual_change,hpi,hpi1990,hpi2000\n01001020100,AL,2024,1.5,110,,\n")
    asked: list[tuple[str, int]] = []
    with pytest.raises(Exception, match="files missing: hpi_at_zip5.xlsx"):
        load("house_prices", 2026, fetch=lambda product, year: asked.append((product, year)))
    assert asked == [("house_prices", 2026)]
    assert query("SELECT count(*) FROM fact.statistics_file") == [(0,)]


def finance(path: Path, name: str, lines: list[str], year: int, archive: str | None = None) -> list[tuple[Any, ...]]:
    target = path / (archive or name)
    text = "".join(line + "\r\n" for line in lines)
    if archive:
        with ZipFile(target, "w") as z:
            z.writestr(name, text)
    else:
        target.write_text(text, encoding="latin-1", newline="")
    return [values for member in ns.published_members(target, name) for _, (_, values) in ns.STATISTICS["government_finances"].read(member, year)]


@pytest.mark.parametrize(("year", "name", "line", "expected"), [
    (1992, "92CensusIndUnit.txt", "012004001     E81          9792II02", (1992, "012004001", "01", "E81", 97, None, "II02")),
    (1995, "FIN95IND.TXT", "0320370030000019X          44959" + "4PY", (1995, "03203700300000", "04", "19X", 44, 1994, "PY")),
    (1998, "98indunit_0701.txt", "0120360010000019T        8187984GNR", (1998, "01203600100000", "01", "19T", 8187, 1994, "GNR")),
    (2000, "00indunit_0925.txt", "0100000000000019H     17405520097  ", (2000, "01000000000000", "01", "19H", 1740552, 1997, None)),
    (2001, "01Indunit_1120.txt", "0100000000000019H     2493130010G", (2001, "01000000000000", "01", "19H", 2493130, 2000, "G")),
    (2002, "2002FinInddiv24_NoImps.txt", "0100000000000019H     2601431", (2002, "01000000000000", "01", "19H", 2601431, 2002, None)),
    (2005, "2004FinInddiv7_noimps060308.txt", "5100000000000019X       -6304", (2004, "51000000000000", "56", "19X", -63, 2004, None)),
    (2016, "2016FinEstDAT_10162019modp_pu.txt", "0300000000000019T      7352842016R", (2016, "03000000000000", "04", "19T", 735284, 2016, "R")),
    (2024, "2024FinEstDAT_07152026modp.txt", "04000022608519U    108940512024R ", (2024, "040000226085", "04", "19U", 10894051, 2024, "R")),
])
def test_an_amount_of_one_government_in_each_layout(tmp_path: Path, year: int, name: str, line: str, expected: tuple[Any, ...]) -> None:
    if len(line) < 31 and year == 2005:
        line = line[:17] + line[17:].strip()[:-2].rjust(12) + "04"
    if year == 2002:
        line = line[:17] + line[17:].strip().rjust(12)
    assert finance(tmp_path, name, [line], year) == [expected]


def test_finance_totals_in_the_long_wide_and_dotted_layouts(tmp_path: Path) -> None:
    assert finance(tmp_path, "92CensusStateTypePU.txt", ["031           E23      1338519292TL"], 1992) == [(1992, "", "04", 1, "E23", 133851, None)]
    assert finance(tmp_path, "98statetypepu_0701.txt", ["092 19A            .         .   98", "001 19A     67189012        0.56 98"], 1998) == [
        (1998, "", "11", 2, "19A", None, None), (1998, "", "00", 1, "19A", 67189012, Decimal("0.56"))]
    wide = [",".join(["x", "A01", *map(str, range(156))])]
    found = finance(tmp_path, "93stlest.txt", [",,U.S. Totals", *wide], 1993)
    assert (len(found), found[0], found[-1]) == (156, (1993, "", "00", 1, "A01", 0, None), (1993, "", "56", 3, "A01", 155, None))
    amounts = ",".join(["5"] * 156)
    assert {row[4] for row in finance(tmp_path, "97CensusStateTypeCD.txt", ["ITE,US", "Pop," + amounts, "A01," + amounts], 1997)} == {"POP"}
    with pytest.raises(DamagedFileError, match="155 amounts"):
        finance(tmp_path, "93stlest.txt", ["x,A01," + ",".join(["5"] * 155)], 1993)


def test_first_and_revised_state_totals_are_told_apart(tmp_path: Path) -> None:
    line = ["001 19T    650952584        0.00 12"]
    assert finance(tmp_path, "12statetypepu.txt", line, 2012, "12statetypepu.zip")[0][1] == "first"
    assert finance(tmp_path, "12statetypepu.txt", line, 2012, "2012_Individual_Unit_File.zip")[0][1] == ""


def test_who_a_government_is(tmp_path: Path) -> None:
    old = "01100200200000 BALDWIN".ljust(78) + " BALDWIN".ljust(31) + "0100399003516000   43671 00 0930 00"
    assert finance(tmp_path, "Fin00gid.txt", [old], 2000)[0][1:8] == ("01100200200000", "01", 1, "BALDWIN", "BALDWIN", "003", "99003")
    documented = "03203700400000EL CAJON CITY".ljust(78) + "San Diego".ljust(35) + "0407321712" + "   101689" + "12" + " " * 13 + "0630" + "12"
    assert finance(tmp_path, "Fin_GID_2012.txt", [documented], 2012) == [
        (2012, "03203700400000", "04", 2, "EL CAJON CITY", "San Diego", "073", "21712", 101689, "12", None, None, None, None, "0630", None, None)]
    with pytest.raises(DamagedFileError, match="state 05 does not belong"):
        finance(tmp_path, "Fin_GID_2012.txt", [documented.replace("0407321712", "0507321712")], 2012)


def test_a_finance_file_of_another_year_or_with_a_bad_year_stops(tmp_path: Path) -> None:
    line = ["0100000000000019H     293472203"]
    assert finance(tmp_path, "2003FinInddiv5_noimps030806.txt", line, 2002) == []
    with pytest.raises(DamagedFileError, match="belongs to 2003"):
        finance(tmp_path, "2003FinInddiv5_noimps030806.txt", line, 2006)
    with pytest.raises(DamagedFileError, match="does not start with a year"):
        finance(tmp_path, "2012FinEstDAT_10162019modp_pu.txt", ["0100000000000019T      7352841912R"], 2012)


def population(path: Path, name: str, lines: list[str], year: int) -> list[tuple[str, tuple[Any, ...]]]:
    (path / name).write_text("".join(line + "\r\n" for line in lines), encoding="latin-1", newline="")
    return [row for member in ns.published_members(path / name, name) for _, row in ns.STATISTICS["county_population_by_age"].read(member, year)]


def test_population_codes_become_dates_and_ages(tmp_path: Path) -> None:
    head = "SUMLEV,STATE,COUNTY,STNAME,CTYNAME,YEAR,AGEGRP,TOT_POP,TOT_MALE,TOT_FEMALE,WA_MALE"
    old = population(tmp_path, "co-est00int-alldata-01.csv", [head, *(f"050,01,001,Alabama,Autauga County,{y},{a},9,5,4,3" for y, a in ((1, 0), (12, 1), (13, 99), (2, 18)))], 2010)
    assert [(str(v[3]), v[4], *v[5:8], v[9], v[13]) for _, v in old] == [
        ("2000-04-01", "base", 0, 0, 0, 9, None), ("2010-04-01", "census", 1, 1, 4, 9, None), ("2010-07-01", "estimate", 99, None, None, 9, None), ("2000-07-01", "estimate", 18, 85, None, 9, None)]
    new = population(tmp_path, "CC-EST2020-ALLDATA.csv", [head, "50,2,63,Alaska,Chugach Census Area,1,0,X,X,X,X", "50,2,63,Alaska,Chugach Census Area,13,1,9,5,4,3"], 2020)
    assert [(v[1], v[2], str(v[3]), v[4], v[6], v[7], v[9]) for _, v in new] == [("02", "063", "2010-04-01", "census", None, None, None), ("02", "063", "2020-07-01", "estimate", 0, 4, 9)]
    six = population(tmp_path, "CC-EST2020-ALLDATA6.csv", [head, *(f"50,1,1,Alabama,Autauga County,{y},0,9,5,4,3" for y in (12, 13, 14))], 2020)
    assert [(str(v[3]), v[4]) for _, v in six] == [("2020-04-01", "estimate")]
    with pytest.raises(DamagedFileError, match="unknown year code 14"):
        population(tmp_path, "CC-EST2020-ALLDATA.csv", [head, "50,1,1,Alabama,Autauga County,14,0,9,5,4,3"], 2020)
    with pytest.raises(DamagedFileError, match="unknown columns new_race"):
        population(tmp_path, "CC-EST2020-ALLDATA.csv", [head + ",NEW_RACE"], 2020)


def test_population_by_single_age_with_a_byte_order_mark(tmp_path: Path) -> None:
    (table, values), = population(tmp_path, "cc-est2025-syasex-72.csv", ['ï»¿"SUMLEV","STATE","COUNTY","STNAME","CTYNAME","YEAR","AGE","TOT_POP","TOT_MALE","TOT_FEMALE"', '050,72,001,"Puerto Rico","Adjuntas Municipio",7,85,9,5,4', ""], 2025)
    assert (table, values[1:3], str(values[3]), values[5:]) == ("county_population_single_age", ("72", "001"), "2025-07-01", (85, "Adjuntas Municipio", 9, 5, 4))


def test_voting_survey_places_codes_and_implied_decimals(tmp_path: Path) -> None:
    from opendiscourse_research.ingestion.cps_voting import layout

    places = {name: years[2024] for name, years in layout().items() if 2024 in years}
    line = [" "] * max(last for _, last, _ in places.values())
    for name, text in {"hrhhid": "000123456789012", "hrhhid2": "00711", "qstnum": "    5", "occurnum": " 1", "gestfips": " 1", "pes1": "-1", "pwsswgt": "  34172275", "pternwa": "      -1"}.items():
        first, last, _ = places[name]
        assert len(text) == last - first + 1
        line[first - 1:last] = text
    (tmp_path / "nov24pub.dat").write_text("".join(line) + "\n\x1a", encoding="latin-1", newline="")
    kind = ns.STATISTICS["voting_survey"]
    member, = ns.published_members(tmp_path / "nov24pub.dat", "nov24pub.dat")
    (number, (table, values)), = kind.read(member, 2024)
    row = dict(zip(layout(), values[1:], strict=True))
    assert (number, table, values[0]) == (1, "cps_voting_person", 2024)
    assert [row[name] for name in ("hrhhid", "gestfips", "pes1", "pwsswgt", "pternwa", "peage")] == ["000123456789012", 1, -1, Decimal("3417.2275"), -1, None]
    (tmp_path / "nov24pub.dat").write_text("".join(line)[:-1] + "\n", encoding="latin-1", newline="")
    with pytest.raises(DamagedFileError, match="characters, expected"):
        list(kind.read(member, 2024))


def test_voting_weights_and_the_other_2010_survey(tmp_path: Path) -> None:
    path = tmp_path / "nov24rep.dat"
    path.write_text("    1 2" + "".join(f"{n:>10}" for n in range(161)) + "\n", encoding="latin-1", newline="")
    kind = ns.STATISTICS["voting_survey"]
    (_, (table, values)), = kind.read(ns.published_members(path, path.name)[0], 2024)
    assert (table, values) == ("cps_voting_weight", (2024, 1, 2, tuple(range(161))))
    assert [kind.wanted(name) for name in ("nov10pub.dat", "nov14rep.dat", "nov10pub_civic.dat", "cps_voting_repwgt_nov24.sas")] == [True, True, False, False]


def test_voting_layout_covers_every_character_once() -> None:
    from opendiscourse_research.ingestion.cps_voting import layout

    for year in range(2010, 2025, 2):
        places = sorted(years[year][:2] for years in layout().values() if year in years)
        assert all(before[1] < after[0] for before, after in pairwise(places)), year
        assert len(places) > 390


JOBS_HEADER = ",".join(f'"{name}"' for name in jobs._TYPES)


def job(area: str, year: int, level: str, *, wages: int = 1000, industry: str = "10", withheld: bool = False, qtr: str = "A", quotient: str = "1.25") -> str:
    mark = "N" if withheld else ""
    numbers = [3, 0, 0, 0, 0, 0, 0] if withheld else [3, 20, wages, 0, 0, 10, 500]
    changes = [1, "0.5", *([0, "0.0"] * 6)] if withheld else [-1, "-0.5", *([2, "10.0"] * 6)]
    return ",".join([f'"{area}"', '"0"', f'"{industry}"', f'"{level}"', '"0"', f'"{year}"', f'"{qtr}"', f'"{mark}"', *map(str, numbers), f'"{mark}"',
                     *[quotient] * 7, f'"{mark}"', *map(str, changes)])


def jobs_text(year: int, *extra: str, states: list[str] | None = None, **values: Any) -> str:
    places = sorted(STATE_FIPS) if states is None else states
    return "\n".join([JOBS_HEADER, *(job(f"{s}000", year, "50", **values) for s in places), *(job(f"{s}001", year, "70", **values) for s in places), *extra]) + "\n"


@pytest.mark.db
def test_jobs_load_in_bulk_and_withheld_figures_are_not_zero(keep: Keep) -> None:
    hidden = job("01001", 1990, "74", industry="11", withheld=True)
    keep("jobs_and_wages", 1990, "1990.annual.singlefile.csv", jobs_text(1990, hidden))
    result = load("jobs_and_wages", 1990)
    assert (result["rows"], result["every_value_matches_source"]) == ({"jobs_and_wages_year": 103}, True)
    assert load("jobs_and_wages", 1990)["already_loaded"]
    with connect() as conn:  # what a restored backup looks like: the list of files without the compressed rows
        clear_range(conn, jobs.LAYOUT, 1990)
        conn.commit()
    assert load("jobs_and_wages", 1990)["rows"] == {"jobs_and_wages_year": 103}
    seen = "SELECT annual_avg_estabs, annual_avg_emplvl, total_annual_wages, lq_total_annual_wages, oty_annual_avg_estabs_chg, oty_annual_avg_emplvl_chg FROM fact.{} WHERE industry_code = '11'"
    assert query(seen.format("jobs_and_wages")) == [(3, None, None, None, 1, None)]
    assert query(seen.format("jobs_and_wages_year")) == [(3, 0, 0, Decimal("1.25"), 1, 0)]
    keep("jobs_and_wages", 1991, "1991.annual.singlefile.csv", jobs_text(1991))
    load("jobs_and_wages", 1991)
    keep("jobs_and_wages", 1990, "1990.annual.singlefile.csv", jobs_text(1990, wages=2000))
    load("jobs_and_wages", 1990)
    assert query("SELECT year, count(*), max(total_annual_wages) FROM fact.jobs_and_wages GROUP BY 1 ORDER BY 1") == [(1990, 102, 2000), (1991, 102, 1000)]
    assert query("SELECT release_year, row_count FROM fact.statistics_file ORDER BY 1") == [(1990, 102), (1991, 102)]


@pytest.mark.db
@pytest.mark.parametrize(("text", "message"), [
    (jobs_text(1990, states=sorted(STATE_FIPS)[1:]), "1 states missing: 01"),
    (jobs_text(1990, quotient="1.256"), "line 2: a value is not a number"),
    (jobs_text(1990, qtr="1"), "not a 1990 average"),
    (jobs_text(1991), "not a 1990 average"),
    (jobs_text(1990).replace("size_code", "size", 1), "unexpected columns"),
    (jobs_text(1990, '"01001","0"'), "jobs and wages 1990"),
])
def test_a_damaged_jobs_file_leaves_the_loaded_year(keep: Keep, text: str, message: str) -> None:
    keep("jobs_and_wages", 1990, "1990.annual.singlefile.csv", jobs_text(1990))
    load("jobs_and_wages", 1990)
    keep("jobs_and_wages", 1990, "1990.annual.singlefile.csv", text)
    with pytest.raises(Exception, match=message):
        load("jobs_and_wages", 1990)
    assert query("SELECT count(*), sum(total_annual_wages) FROM fact.jobs_and_wages") == [(102, 102000)]
    assert query("SELECT count(*) FROM fact.statistics_file") == [(1,)]


def test_job_codes_keep_their_printed_form(tmp_path: Path) -> None:
    path = written(tmp_path, "industry_titles.csv", '"industry_code","industry_title"\n"31-33","NAICS 31-33 Manufacturing"\n')
    assert rows("jobs_and_wages_codes", path, "industry_titles.csv", 2026) == [("jobs_and_wages_code", {"kind": "industry", "code": "31-33", "title": "NAICS 31-33 Manufacturing"})]


REPORT = """01 001   Autauga Total Migration  Al       40              100
  01 101 Montgomery               Al        30  75.00        70  70.00
  57 001 Foreign / Overseas       FR         d      d         d      d
   Same State                               10  25.00        30  30.00
      01 001   County Non-Migrants       10785            26703
48 269   King Total Migration Flo Tx         8               21
   All Migration Flows                       8-800.00        21*******
      48 269   County Non-Migrants          -1               -1
"""
MOVES_HEAD = "\ufeffy2_statefips,y2_countyfips,y1_statefips,y1_countyfips,y1_state,y1_countyname,n1,n2,agi\n"


def test_migration_reports_get_the_codes_of_later_years(tmp_path: Path) -> None:
    archive = tmp_path / "1990to1991countymigration.zip"
    with ZipFile(archive, "w") as made:
        made.writestr("1990to1991CountyMigration/1990to1991CountyMigrationInflow/C9091ali.txt", REPORT)
    found = [row for _, row in rows("county_migration", archive, archive.name, 1991)]
    assert [(r["county_fips"], r["other_state_fips"] + r["other_county_fips"], r["returns"], r["withheld"]) for r in found] == [
        ("001", "00001", 40, False), ("001", "01101", 30, False), ("001", "57001", None, True), ("001", "63010", 10, False), ("001", "63050", 10785, False),
        ("269", "00001", 8, False), ("269", "63030", 8, False), ("269", "63050", None, True)]
    assert {r["direction"] for r in found} == {"in"}


def test_migration_report_that_does_not_add_up_stops(tmp_path: Path) -> None:
    text = REPORT.replace("  57 001 Foreign / Overseas       FR         d      d         d      d\n", "").replace("30  75.00", "29  75.00")
    path = written(tmp_path, "report.txt", text)
    with pytest.raises(DamagedFileError, match=r"Autauga Total Migration differ from its total by \(1, 0\)"):
        list(migration._printed(Member(path, "C9091ali.txt", None), 1991, "in"))


def test_migration_national_text_keeps_median_income_and_withheld_flows(tmp_path: Path) -> None:
    text = "01 001 96 000 AL Autauga County Tot Mig-US & For           1844        4662       77171    24833\n01 001 57 009 FR Foreign - Other flows                    -1          -1          -1       -1\n"
    path = written(tmp_path, "countyout0506.dat", text)
    first, second = (row for _, row in rows("county_migration", path, "countyout0506.dat", 2006))
    assert (first["direction"], first["name"], first["people"], first["income_thousands"], first["median_income"]) == ("out", "Autauga County Tot Mig-US & For", 4662, 77171, 24833)
    assert (second["withheld"], second["returns"], second["income_thousands"], second["median_income"]) == (True, None, None, None)


def test_two_different_lines_for_one_group_are_both_kept(tmp_path: Path) -> None:
    path = tmp_path / "countyinflow1112.csv"
    line = "53,033,57,009,FR,Foreign - Other flows,"
    path.write_text(MOVES_HEAD + line + "33,100,756\n" + line + "11,26,893\n" + line + "11,26,893\n", encoding="utf-8")
    assert [(row["part"], row["returns"]) for _, row in rows("county_migration", path, path.name, 2012)] == [(1, 33), (2, 11), (2, 11)]


class _Book:
    """A workbook as ``xlrd`` shows it."""

    def __init__(self, lines: list[list[Any]]) -> None:
        self.lines, self.nrows = lines, len(lines)

    def sheets(self) -> list[_Book]:
        return [self]

    def row_values(self, number: int) -> list[Any]:
        return self.lines[number]


def test_a_workbook_covers_one_state_whatever_a_misprint_says(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import xlrd

    title = ["FIPS Code", "", "", "", "", "and county by county detail", "", "", "income"]
    flows = [["39", "000", "96", "000", "OH", "Total Mig - US & For", 9.0, 20.0, 5.0], ["39", "001", "39", "003", "OH", "Allen", "r   7", 9.0, -3.0]]
    misprint = [" ", "000", "97", "000", "OH", "Total Mig - US", 8.0, 19.0, 4.0]
    path = written(tmp_path, "co102oho.xls", "not opened")
    monkeypatch.setattr(xlrd, "open_workbook", lambda file_contents: _Book([title, misprint, *flows]))
    found = [row for _, (_, row) in migration.read_migration(Member(path, "co102oho.xls", None), 2002)]
    assert [(row[1], row[2], row[9:12]) for row in found] == [("out", "39", ("Total Mig - US", 8, 19)), ("out", "39", ("Total Mig - US & For", 9, 20)), ("out", "39", ("Allen", 7, 9))]
    monkeypatch.setattr(xlrd, "open_workbook", lambda file_contents: _Book(flows * 3 + [[str(n), *flows[0][1:]] for n in range(10, 17)]))
    with pytest.raises(DamagedFileError, match="one state expected"):
        list(migration.read_migration(Member(path, "co102oho.xls", None), 2002))


def test_national_totals_at_the_start_of_a_state_file_stay_national(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import xlrd

    nation = [["00", "000", str(code), "000", "US", "Total Mig", 6590573.0, 2.0, 3.0] for code in (96, 97, 98)]
    state = [["01", "000", str(code), "000", "AL", "Total Mig", 95883.0, 2.0, 3.0] for code in (96, 97, 98)]
    path = written(tmp_path, "co967ali.xls", "not opened")
    monkeypatch.setattr(xlrd, "open_workbook", lambda file_contents: _Book([*nation, *state]))
    found = [row for _, (_, row) in migration.read_migration(Member(path, path.name, None), 1997)]
    assert [(row[2], row[10]) for row in found] == [("00", 6590573)] * 3 + [("01", 95883)] * 3
    monkeypatch.setattr(xlrd, "open_workbook", lambda file_contents: _Book(nation))
    assert [row[2] for _, (_, row) in migration.read_migration(Member(path, path.name, None), 1997)] == ["00"] * 3


def test_a_blank_migration_report_stops(tmp_path: Path) -> None:
    path = written(tmp_path, "C9091ali.txt", "\n\n")
    with pytest.raises(DamagedFileError, match="no county found"):
        list(migration._printed(Member(path, path.name, None), 1991, "in"))


def test_migration_reads_each_archive_once() -> None:
    kept = ["1992to1993CountyMigration/x/C9293Ali.xls", "countyin0506.dat", "ci0708us.dat", "countyinflow1112.csv", "countyoutflow2324.csv"]
    left = ["co0506ALi.xls", "countyinflow0809.csv", "countyinflow1011.csv", "county_migration0506.txt", "stateinflow2324.csv"]
    assert [name for name in kept + left if migration.migration_file(name)] == kept


@pytest.mark.db
def test_migration_loads_and_a_missing_state_leaves_it(keep: Keep) -> None:
    states = sorted(STATE_FIPS)

    def files(names: list[str]) -> None:
        for direction in ("in", "out"):
            own, other = ("y2", "y1") if direction == "in" else ("y1", "y2")
            head = MOVES_HEAD.lstrip("\ufeff").replace("y2", "own").replace("y1", "other").replace("own", own).replace("other", other)
            keep("county_migration", 2024, f"county{direction}flow2324.csv", head + "".join(f"{s},001,97,000,XX,Total,20,40,-5\n" for s in names))

    files(states)
    assert load("county_migration", 2024)["rows"] == {"county_migration": 102}
    files(states[1:])
    with pytest.raises(Exception, match="1 states missing: 01"):
        load("county_migration", 2024)
    assert query("SELECT count(*), min(income_thousands) FROM fact.county_migration") == [(102, -5)]


INCOME_TOP = [["", "", "", "", "", "", "", "", "", ""]] * 4 + [
    ["", "", "", "", "", "", "", "", "DIVIDENDS", ""], ["", "", "", "", "NUMBER OF", "NUMBER OF", "ADJUSTED", "WAGES &", "BEFORE", "INTEREST"],
    ["", "CODES", "", "COUNTY", "RETURNS", "EXEMPTIONS", "GROSS INCOME", "SALARIES", "EXCLUSION", "RECEIVED *"]]


def old_income(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, year: int, lines: list[list[Any]]) -> list[dict[str, Any]]:
    import xlrd

    book = _Book(INCOME_TOP + lines)
    book.ncols, book.cell_value = 10, lambda row, column: book.lines[row][column]  # type: ignore[attr-defined]
    monkeypatch.setattr(xlrd, "open_workbook", lambda file_contents: book)
    path = written(tmp_path, "state.xls", "not opened")
    names = ns._columns("county_income")[2:]
    return [dict(zip(names, row, strict=True)) for _, (_, row) in income.read_income(Member(path, "state.xls", None), year)]


def test_old_county_income_keeps_withheld_and_misprinted_figures_apart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    total = ["", "", "", "", 30.0, 60.0, 900.0, 700.0, 10.0, 20.0]  # 1990 prints no codes for the state
    lines = [total, ["", 2.0, 90.0, "Fairbanks North Star Borou", "gh            20", 40.0, 600.0, 500.0, "d", 12.0],
             ["", 2.0, 100.0, "Haines", 10.0, 20.0, 300.0, 200.0, 4.0, 8.0], ["", 2.0, 105.0, "Kalawao", *[-1.0] * 6]]
    state, fairbanks, haines, withheld = old_income(tmp_path, monkeypatch, 1990, lines)
    assert (state["state_fips"], state["county_fips"], state["n1"], state["a00100"]) == ("02", "000", 30, 900)
    assert (fairbanks["name"], fairbanks["n1"], fairbanks["a00600"], fairbanks["interest_all"]) == ("Fairbanks North Star Borough", 20, None, 12)
    assert (haines["agi_class"], haines["a00300"], haines["n1"]) == (0, None, 10)
    assert (withheld["n1"], withheld["a00100"], withheld["interest_all"]) == (None, None, None)
    [california] = old_income(tmp_path, monkeypatch, 1989, [["", "90", "001", "Alameda", 5.0, 9.0, 40.0, 30.0, 2.0, 1.0]])
    assert california["state_fips"] == "06"


def test_old_county_income_without_a_county_stops_unless_it_is_the_sum(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [["", 46.0, 0.0, "TOTAL", 5.0, 9.0, 40.0, 30.0, 2.0, 1.0], ["", 46.0, 3.0, "AURORA", 5.0, 9.0, 40.0, 30.0, 2.0, 1.0]]
    assert len(old_income(tmp_path, monkeypatch, 1991, [*lines, ["", "", "", "", 10.0, 18.0, 80.0, 60.0, 4.0, 2.0]])) == 2
    with pytest.raises(DamagedFileError, match="figures without a county"):
        old_income(tmp_path, monkeypatch, 1991, [*lines, ["", "", "", "", 11.0, 18.0, 80.0, 60.0, 4.0, 2.0]])


def income_csv(year: int, lines: list[tuple[str, str, str]]) -> str:
    names = [name for name, (_, years) in income.columns().items() if year in years]
    figures = "".join(f",{7 if name == 'n1' else 0.0001}" for name in names)
    return ",".join(["STATEFIPS", "STATE", "COUNTYFIPS", "COUNTYNAME", "agi_stub", *names]) + "\n" + "".join(f"{s},XX,{c},Place,{k}{figures}\n" for s, c, k in lines)


def test_county_income_classes_have_the_bounds_of_their_year_and_new_columns_stop(tmp_path: Path) -> None:
    for year, below in ((2011, 25_000), (2023, 10_000)):
        path = written(tmp_path, f"{year - 2000}incyallagi.csv", income_csv(year, [("1", "3", "2")]))
        [(_, row)] = rows("county_income", path, path.name, year)
        assert (row["state_fips"], row["county_fips"], row["agi_from"], row["agi_below"], row["n1"], str(row["a00100"])) == ("01", "003", 1, below, 7, "0.0001")
        assert row["interest_all"] is None
    path = written(tmp_path, "23incyallagi.csv", income_csv(2022, [("1", "3", "2")]))
    with pytest.raises(DamagedFileError, match="columns differ from the list for 2023"):
        rows("county_income", path, path.name, 2023)
    assert [name for name in ("10incyal.xls", "89incyallnoagi.csv", "10incbsa.csv", "ALASKA97ci.xls", "12cyallagi.csv") if income.income_file(name)] == ["ALASKA97ci.xls", "12cyallagi.csv"]


@pytest.mark.db
def test_county_income_loads_only_when_classes_add_up(keep: Keep) -> None:
    states = sorted(STATE_FIPS)
    keep("county_income", 2023, "23incyallnoagi.csv", income_csv(2023, [(s, c, "0") for s in states for c in ("000", "001")]))
    keep("county_income", 2023, "23incyallagi.csv", income_csv(2023, [(s, c, "2") for s in states for c in ("000", "001")]))
    assert load("county_income", 2023)["rows"] == {"county_income": 204}
    keep("county_income", 2023, "23incyallagi.csv", income_csv(2023, [(s, c, "2") for s in states for c in ("000", "001")][1:]))
    with pytest.raises(Exception, match="do not add up to the total in 1 areas, first 01000"):
        load("county_income", 2023)
    assert query("SELECT count(*) FROM fact.county_income") == [(204,)]
    assert query("SELECT col_description('fact.county_income'::regclass, attnum) FROM pg_attribute WHERE attrelid = 'fact.county_income'::regclass AND attname = 'n1'") == [("Number of returns",)]
