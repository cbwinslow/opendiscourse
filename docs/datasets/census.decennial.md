# 2010 and 2020 census counts

Every table of the 2020 Demographic and Housing Characteristics file and of 2010 Summary File 1, for every area they cover: nation, states, counties, towns, districts, ZIP areas, tracts,
block groups and single blocks. Use it for exact counts of people by age, sex, race, household and housing. For income, education or rent use the
[Census area tables](census.acs_5_bulk.md). The 2000 census is not loaded yet; the [charter](../../inventory/charters/census.decennial.yaml) lists what is missing.

| Table | One row is |
|---|---|
| `fact.decennial_value` | one table for one area: its figures, in one list |
| `fact.decennial_area` | one area, with every published code, its name, land and water area, total people (`pop100`) and homes (`hu100`) |
| `fact.decennial_table` | one table: title and who it describes |
| `fact.decennial_field` | one figure of a table: `position` is its place in the list |

- **Load:** `research-db download-census decennial_dhc --year 2020` (14.2 GB), then `research-db load-decennial --year 2020`; for 2010 `decennial_sf1` and `--year 2010`. Every figure is compared with the files, one table at a time; a rerun continues.
- **Read one figure everywhere:** `fact.decennial_numbers(field, year, level, state)`. Levels: `010` nation, `040` state, `050` county, `140` tract, `150` block group, `100` block,
  `160` city or town, `500` congressional district, `860` ZIP area. The state (two digits) is optional; give it for blocks.
- **Read every table of one area:** `fact.decennial_profile('0500000US51059', 2020)`.
- **Find a field:** search `fact.decennial_field.label` and `fact.decennial_table.title`. Labels are indented by meaning only: read them in order of `position`.
- **Join** on the code after `US` in `geoid`: `0500000US51059` is county `51059`. Blocks have 15 digits.

## Traps
- **The same table can have another name in the other census**, and its fields always do (`P0010001` in 2020, `P001001` in 2010). Compare titles and labels, not names.
- **Areas change between censuses.** Tracts, block groups and blocks were redrawn; districts of 2010 are those of the 111th Congress. States and most counties can be compared directly.
- Census prints no GEOID for 2010. Ours follow the API's pattern; they were compared for 25 kinds of area, the common ones among them, and not for the rarer ones (parts of tribal areas and of metro areas).
- **Small counts of 2020 are deliberately blurred.** Census adds random noise to protect privacy, so a single block can be wrong or impossible. State totals of people are exact. Add blocks up before using them.
- **Blocks, block groups and tracts have fewer tables.** Tables whose name starts with `PCT` or `HCT` stop at the tract, and `PCO` at the county.
- **`geocomp` other than `00` marks part of an area**, such as its rural part. Adding those to whole areas counts people twice. `decennial_numbers` gives whole areas only.
- **Puerto Rico is included**, and the national totals (308,745,538 in 2010, 331,449,281 in 2020) are without it.
- **Medians do not add up** (table `P13`). A median of an area without people is NULL.
- Look the keys up first when writing your own query, as the two functions do; joining the value table by name reads all of it.
- `fact.decennial_dhc_value` is an older copy of two figures for states and counties. Do not use it: most of its rows are parts of areas.

## Example: the ten counties with the largest share of people aged 85 and over
```sql
SELECT a.name, round((100 * (o.figure + w.figure) / a.pop100)::numeric, 1) AS percent
FROM fact.decennial_numbers('P0120025', 2020, '050') o JOIN fact.decennial_numbers('P0120049', 2020, '050') w USING (geoid)
JOIN fact.decennial_area a ON a.geoid = o.geoid AND a.census_year = 2020 WHERE a.pop100 > 0 ORDER BY percent DESC LIMIT 10;
```

Source: U.S. Census Bureau, 2010 Census Summary File 1 (Urban/Rural Update) and 2020 Census Demographic and Housing Characteristics File. [Field list](../../inventory/fields/census.decennial.yaml)
