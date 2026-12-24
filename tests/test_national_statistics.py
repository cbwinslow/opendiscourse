"""National statistics: the published layouts, exact repeats, contradictions, replacement and failure leave nothing half done."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from decimal import Decimal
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
from opendiscourse_research.files import DamagedFileError, checksum
from opendiscourse_research.ingestion import national_statistics as ns
from opendiscourse_research.ingestion.census_files import STATE_FIPS, products
from opendiscourse_research.ingestion.connector import run_connector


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
