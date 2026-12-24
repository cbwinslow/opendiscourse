# Census survey tables for every area (ACS 5-year)

Every table the American Community Survey publishes, for every place it publishes: nation, states, counties, cities, tracts, block groups, districts, ZIP areas
and more. Use it for income, rent, education, commuting, health cover or language of a place.

| Table | One row is |
|---|---|
| `fact.acs_area_value` | one table for one place: its estimates and margins of error, in two lists |
| `fact.acs_area` | one place in one release, with the publisher's codes and name |
| `fact.acs_area_table` | one loaded table: title, who it describes, how many places it covers |
| `fact.acs_area_field` | one line of a table's description; `position` is the number's place in the lists, and headings have none |
| `fact.acs_area_row` (view) | the same values with readable keys |

- **Load:** `research-db download-census acs5_areas --year 2022`, then `research-db load-area-tables --year 2022`. It compares every number with the published files, 50 tables
  at a time; a rerun continues. Releases 2021-2024 so far.
- **Read one number everywhere:** `fact.acs_area_numbers(field, year, level)`. Levels: `010` nation, `040` state, `050` county, `140` tract, `150` block group, `160` city or
  town, `500` congressional district, `860` ZIP area. An unknown field is an error.
- **Read every table of one place:** `fact.acs_area_profile('0500000US51059', 2022)`. Use it, not the view, for a single place: the view reads the whole release.
- **Find a field:** search `fact.acs_area_field.label` and `fact.acs_area_table.title`.
- **Join** on the official code after `US` in `geo_id`: `0500000US51059` is county `51059`. Always use boundaries of the release's year.

## Traps
- **Negative markers are published values.** `-666666666` means no estimate; `-222222222`, `-333333333` and `-555555555` stand in margins. Exclude them before calculating.
- **Counts add up; medians and percentages do not.** A county's median income is not the average of its tracts' medians.
- Small areas have wide margins of error, and many tables skip block groups.
- `component` other than `00` marks part of a place, such as its rural part. Adding those to whole places counts people twice. `acs_area_numbers` gives whole places only.
- `area_no` changes between releases. Compare years on `geo_id`, and only where windows do not overlap.

## Example: the ten counties with the highest median household income
```sql
SELECT name, estimate, margin FROM fact.acs_area_numbers('B19013_001', 2022, '050') WHERE estimate >= 0 ORDER BY estimate DESC LIMIT 10;
```

Publisher: <https://www.census.gov/programs-surveys/acs/data/summary-file.html>.
