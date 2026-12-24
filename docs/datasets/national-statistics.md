# National statistics for places

Five official datasets that describe states, counties, school districts, ZIP areas and census tracts. They share one loader and
sit next to votes, awards and survey data through the same FIPS codes. Each covers the whole nation and every year published, except the gaps named below.

| Product (`load-statistics` name) | Years | Tables | One row is |
|---|---|---|---|
| Poverty and income, SAIPE (`poverty_and_income`) | 1993, 1995-2025 | `fact.poverty_estimate` | a county or state in a year |
| | | `fact.poverty_school_district` | a school district in a year |
| Health insurance, SAHIE (`health_insurance`) | 2005-2024 | `fact.health_insurance_estimate` | a county or state, year, and group by age, race, sex and income |
| Building permits (`building_permits`) | 1980-2025 | `fact.building_permit` | a state, county (from 1990) or permit office in a year |
| House prices, FHFA (`house_prices`) | 1975-2025 | `fact.house_price_year` | an area in a year: tract, ZIP5, ZIP3, county, metro area, state, nation |
| | 1975-2026 | `fact.house_price_period` | a large area in a month or quarter, per kind of index |
| Regional accounts, BEA (`regional_economy`) | 1929-2025 | `fact.regional_economy_value` | a line of a BEA table for an area and year (a view) |

- **Load:** `research-db load-statistics building_permits --year 2025`. It downloads the files when none are kept, compares every stored value with them, and saves the
  year only if all match. House prices and regional accounts have one release, `--year 2026`, that holds every year.
- **Newer files:** add `--refresh`. A new release replaces the old rows in one step.
- **Source of a row:** `file_no` points to `fact.statistics_file`, which names the kept file; `source_line` is the line in it.
- **Checks:** `statistics-years-complete`, `statistics-match-files` and `permits-add-up` in `inventory/checks.yaml`.

## Joins
County: `state_fips || county_fips` equals the five-digit code used elsewhere; `county_fips = '000'` is the state, and `state_fips = '00'` in the poverty table is the nation.
House prices use `area_code`: 11 digits for a tract, 5 for a county, and a two-digit state code at level `cbsa` for the part of a state outside metro areas.
BEA uses `geo_fips` (`01000` is Alabama, `00000` the nation) and its own codes for some Virginia counties joined with independent cities.
**Use the boundaries of the row's own year.** Connecticut's counties became planning regions in 2022.

## Traps
- **Permit values:** state rows are in thousands of dollars, county and place rows in dollars.
- **Permits:** the plain columns include estimates for offices that did not report; `_reported` columns do not. State rows also hold totals: `state_fips` is `R1`-`R4` for regions, `D1`-`D9` for divisions and `US` for the nation. Leave them out before adding up states.
- **Metro codes in permits:** `msa_or_cmsa` holds an ordinary metro area or a consolidated one, as printed; `cbsa` and `csa` replace it from 2003.
- **Puerto Rico 2022:** Census printed its state row in dollars, not thousands. The row is stored as printed.
- **Territories in permits:** through 2021 the state code is `43` for Puerto Rico and `52` for the Virgin Islands; from 2022 the usual `72` and `78`. The `US` line leaves them out.
- **Health insurance:** filter all four categories. `0` means everyone: `agecat = 0` (under 65), `racecat = 0`, `sexcat = 0`, `iprcat = 0`. The income groups overlap.
  The year 2013 has two versions, `Original` and `Updated`. 2005 prints `people_all_incomes` instead of `people`.
- **Poverty and health figures are estimates.** Use the bounds or margins (90 percent) before calling two places different.
- **House prices:** an index, not a price. Compare changes of one area, never the levels of two areas.
- **BEA:** a missing value has the publisher's mark in `note`: `(D)` withheld to protect a business, `(NA)` not available.

## Known gaps
- Census publishes no poverty file for 1994, only states for 1996, and no school districts for 1993, 1996 and 1998.
- Census's server refused downloads of poverty 1997, 2006 and 2008 in December 2026, so they are not loaded yet.
- The 1993 median incomes of Kalawao County, Hawaii, and Yellowstone National Park, Montana, differ between two Census files; the state's own file is kept.
- 2014 and 2015 county permits list four Alaska areas and St. Mary's County, Maryland, twice under two names; one is kept.

## Examples
```sql
-- Children in poverty and people without insurance, by county, 2024
SELECT p.name, p.postal, p.poor_0_17_pct, h.uninsured_pct
FROM fact.poverty_estimate p JOIN fact.health_insurance_estimate h USING (year, state_fips, county_fips)
WHERE p.year = 2024 AND p.county_fips <> '000' AND (h.agecat, h.racecat, h.sexcat, h.iprcat) = (0, 0, 0, 0)
ORDER BY 3 DESC NULLS LAST LIMIT 10;

-- What a BEA table measures, then one line of it for one county
SELECT line_code, description, unit FROM fact.regional_economy_line WHERE table_name = 'CAINC1' ORDER BY 1;
SELECT year, value FROM fact.regional_economy_value WHERE table_name = 'CAINC1' AND line_code = 3 AND geo_fips = '01001' ORDER BY 1;
```

Publishers: [SAIPE](https://www.census.gov/programs-surveys/saipe.html), [SAHIE](https://www.census.gov/programs-surveys/sahie.html),
[Building Permits](https://www.census.gov/construction/bps/), [FHFA](https://www.fhfa.gov/data/hpi), [BEA](https://www.bea.gov/data/economic-accounts/regional).
