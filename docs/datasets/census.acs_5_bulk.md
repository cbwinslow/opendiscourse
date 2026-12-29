# Census survey tables for every area (ACS 5-year and 1-year)

Every table the American Community Survey publishes, for every place it publishes: nation, states, counties, cities, tracts, block groups, districts, ZIP areas
and more. Use it for income, rent, education, commuting, health cover or language of a place.

| Table | One row is |
|---|---|
| `fact.acs_area_value` | one table for one place: its estimates and margins of error, in two lists |
| `fact.acs_area` | one place in one release, with the publisher's codes and name |
| `fact.acs_area_table` | one loaded table: title, who it describes, how many places it covers |
| `fact.acs_area_field` | one line of a table's description; `position` is the number's place in the lists, and headings have none |
| `fact.acs_area_row` (view) | the same values with readable keys |

- **Load:** `research-db download-census acs5_areas --year 2022`, then `research-db load-area-tables --year 2022`. It compares every number with the published files, 10 tables
  at a time; a rerun continues. Every release from 2009 on; before 2021 the place codes and missing figures were printed differently (see below).
- **One-year figures:** `research-db download-census acs1_areas --year 2024`, then `research-db load-area-tables --window 1 --year 2024`. They sit in the same tables with
  `window_years = 1`; read them with a fourth value, `fact.acs_area_numbers('B19013_001', 2024, '040', 1)`. Releases 2007-2019 and 2021 on. Fresher, but only for areas of 65,000 people or more and without
  tracts or block groups. 2020 has no standard one-year release.
- **Read one number everywhere:** `fact.acs_area_numbers(field, year, level)`. Levels: `010` nation, `040` state, `050` county, `140` tract, `150` block group, `160` city or
  town, `500` congressional district, `860` ZIP area. An unknown field is an error.
- **Read every table of one place:** `fact.acs_area_profile('0500000US51059', 2022)`. Use it, not the view, for a single place: the view reads the whole release.
- **Look the keys up first when writing your own query:** `WHERE table_key = (SELECT table_key FROM fact.acs_area_table WHERE ...)` answers in a tenth of a second. Joining
  the value table to the lists by name reads the whole release and ran past a minute.
- **Size and speed, 2022:** 1,182 tables, 619,340 places, 384 million rows; 20 GB instead of 131. One figure for every county takes 0.3 seconds, for every tract 0.6.
- **Without SQL:** `research-db census "median household income"` finds the figure and names the releases your database holds; `research-db census B19013_001 --place "Fairfax County, Virginia"` follows it through every release held;
  `research-db census B19013_001 --level county` compares all counties (`--csv` for a file, `--state 51`, `--year`, `--one-year`). The same lookups are in the API and the AI tools
  ([explorer guide](../EXPLORER-QUICKSTART.md)). They turn the negative markers below into notes, keep the two lengths apart, and say when a line meant something else in another year.
- **Find a field:** search `fact.acs_area_field.label` and `fact.acs_area_table.title`.
- **Join** on the official code after `US` in `geo_id`: `0500000US51059` is county `51059`. Always use boundaries of the release's year.

## Traps
- **Negative markers are published values.** `-666666666` means no estimate; `-222222222`, `-333333333` and `-555555555` stand in margins. Exclude them before calculating.
- **Counts add up; medians and percentages do not.** A county's median income is not the average of its tracts' medians.
- Small areas have wide margins of error, and many tables skip block groups.
- `component` other than `00` marks part of a place, such as its rural part. Adding those to whole places counts people twice. `acs_area_numbers` gives whole places only.
- **Do not mix the two lengths in one series.** A five-year figure is an average over five years; a one-year figure is one year.
- **Before 2021** a NULL is a figure the publisher could not compute (printed as `.`), and no row means the table was not published for that place. `geo_id` has today's spelling
  in every year; `published_geo_id` is what the older files print.
- **Dollars are those of the release year.** Incomes and rents of different releases are not adjusted to each other.
- Congressional and state legislative districts have the session in their `geo_id`, so a redrawn district is another place.
- A table can change its lines between releases while keeping its number. Compare `fact.acs_area_field.label` before comparing years.
- `area_no` changes between releases. Compare years on `geo_id`, and only where windows do not overlap.

## Example: the ten counties with the highest median household income
```sql
SELECT name, estimate, margin FROM fact.acs_area_numbers('B19013_001', 2022, '050') WHERE estimate >= 0 ORDER BY estimate DESC LIMIT 10;
```

Publisher: <https://www.census.gov/programs-surveys/acs/data/summary-file.html>.

## Joining

- To the place list: `split_part(geo_id, 'US', 2)` equals `core.geography.geoid` for states (`040`), counties (`050`), county subdivisions (`060`), tracts (`140`), block groups (`150`), places (`160`)
  and ZIP areas (`860`), each with its own `geography_type`. Loading a release adds the areas the list lacks. From 2022 Connecticut uses nine planning regions instead of counties, so its codes differ from earlier years:
  `core.geography_crosswalk` with `metadata->>'family' = 'connecticut_regions'` leads from the old area (`from_geography_id`) to the new one.
- **A gap in the published files (measured 2026-12-29):** the 2023 and 2024 five-year population files (`B01003`) leave out some tracts and block groups of Suffolk County, New York, and in 2023 also of Ulster County.
  Tracts add up to 83,200 people fewer than the nation in 2023 and 77,579 fewer in 2024. Our totals equal the files' own. The county figures are complete: use them for those two counties.
  Why Census left them out is not known to us.
