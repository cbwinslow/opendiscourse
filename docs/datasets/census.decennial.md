# 2000, 2010 and 2020 census counts

Every table of the 2020 Demographic and Housing Characteristics file and of Summary File 1 of 2010 and 2000, for every area they cover: nation, states, counties, towns, districts, ZIP areas, tracts,
block groups and single blocks. Use it for exact counts of people by age, sex, race, household and housing. For income, education or rent use the
[Census area tables](census.acs_5_bulk.md). The [charter](../../inventory/charters/census.decennial.yaml) lists the census products that are not loaded.

| Table | One row is |
|---|---|
| `fact.decennial_value` | one table for one area: its figures, in one list |
| `fact.decennial_area` | one area, with every published code, its name, land and water area, total people (`pop100`) and homes (`hu100`) |
| `fact.decennial_table` | one table: title and who it describes |
| `fact.decennial_field` | one figure of a table: `position` is its place in the list |

- **Load:** `research-db download-census decennial_dhc --year 2020` (14.2 GB), then `research-db load-decennial --year 2020`; for 2010 and 2000 `decennial_sf1` and that year. Every figure is compared with the files, one table at a time; a rerun continues.
- **Read one figure everywhere:** `fact.decennial_numbers(field, year, level, state)`. Levels: `010` nation, `040` state, `050` county, `140` tract, `150` block group, `100` block,
  `160` city or town, `500` congressional district, `860` ZIP area. The state (two digits) is optional; give it for blocks.
- **Districts of today:** `decennial_numbers` takes a Congress as its last argument: `fact.decennial_numbers('P0010001', 2020, '500', NULL, 119)` counts the people of 2020 in the districts of the 119th Congress.
  118 and 119 are loaded with `research-db download-census decennial_cd119 --year 2020` and `research-db load-decennial --year 2020 --congress 119`, after the census itself. State senate (`610`) and state house (`620`)
  districts are those of 2022 beside the 118th and those of 2024 beside the 119th. A district code `ZZ` means no district is defined there (water in Connecticut, Illinois and New Hampshire); no one lives in those.
- **Which tracts and counties lie in a district, and how many of their people:** levels `511` (tract by congressional district), `510` (county), `631` and `636` (tract by state senate and house district) of the same
  call. These are counts of the census, not estimates by area, so they are the best weights for moving tract figures to a district.
- **Voting districts of 2020:** `fact.decennial_numbers('P1_001N', 2020, '700', '10')` counts the people of each in Delaware. Fields are named as in Census's API: `P1_` race, `P2_` Hispanic origin and race, `P3_` and `P4_` the same
  for people of 18 and over, `P5_` group quarters (prisons, dormitories), `H1_` occupied and vacant homes. Load with `research-db download-census decennial_pl --year 2020` and `research-db load-decennial --year 2020 --redistricting`.
- **American Samoa, Guam, the Northern Mariana Islands and the U.S. Virgin Islands (2020):** `fact.decennial_numbers('P1_001N', 2020, '050', '66')` counts the people of Guam; the codes are `60`, `66`, `69` and `78`.
  The territory must be named, because the national files leave these four out. Their census also asked about income, work, schooling, birthplace and homes, which the survey tables do not cover there.
  Load with `research-db download-census decennial_islands --year 2020` and `research-db load-decennial --year 2020 --islands`. Each has its own `product` in `fact.decennial_table` (`decennial_island_gu`).
- **Read every table of one area:** `fact.decennial_profile('0500000US51059', 2020)`.
- **Find a field:** search `fact.decennial_field.label` and `fact.decennial_table.title`. Labels are indented by meaning only: read them in order of `position`.
- **Join** on the code after `US` in `geoid`: `0500000US51059` is county `51059`. Blocks have 15 digits.

## Traps
- **The same table can have another name in the other census**, and its fields always do (`P0010001` in 2020, `P001001` in 2010 and 2000). Compare titles and labels, not names.
- **Areas change between censuses.** Tracts, block groups and blocks were redrawn; districts of 2010 are those of the 111th Congress and of 2000 those of the 106th. Metro areas of 2000 follow older rules (`msacmsa`, `pmsa`, `necma`). States and most counties can be compared directly.
- **Without a Congress, level `500` of 2020 means the old lines of the 116th Congress** (elected in 2018). For districts drawn after the census, always give 118 or 119. Their GEOIDs differ in the version: `5001600US`, `5001800US`, `5001900US`.
- **A table number of one island territory often means something else in another.** Of the 443 numbers that all four share, only 56 have the same title everywhere; races and birthplaces differ most. Compare titles.
  Homes are counted down to the block there, people to the block group, and most tables stop at the tract. `pop100` and `hu100` are filled only for areas in the demographic profile; use `P1` and `H1`.
- **Small areas of the island territories can lack everything but homes.** Where all people of an area live in one block, Census prints only `H1`: 2 tracts and 9 block groups of Guam, 1 block group of the Northern
  Mariana Islands and 42 places. So the tracts of Guam add up to 60 people fewer than Guam, its block groups to 2,912 fewer. Counties are complete.
- **Many figures of small areas of Guam are withheld** because too few homes answered every question; they are empty, not zero.
- Census prints no GEOID for 2010 or 2000. Ours follow the API's pattern: about 42,000 of 25 kinds of area were compared for 2010 and 48,670 of 66 kinds for 2000. The rarer kinds of 2010 (parts
  of tribal and metro areas) were not.
- **Blocks are level 101 in the 2000 area list** and 100 in the other two. `fact.decennial_numbers` takes 100 for all three.
- **Urban and rural counts of 2000 (`P002`, `H002`) exist only in the national file.** For areas that only a state file has, everyone is under "Not defined for this file". Census's online service has them for tracts, so a missing count is not a zero.
- **Parts of the districts of 2000 come from the national file.** In the state files, each part of a congressional district (level 500, `geocomp` other than `00`) also counts the people of the district's tribal land, so California's
  districts hold 6,012 people too many in 23 of 24 parts. In the national file they add up to the state in all 1,300 cases.
- **A few median ages of 2000 differ between Census's own files** (table `P013` and its versions by race): 418 area rows, by 0.1 year, or 0.5 against 1.0. We keep the national file's figure.
- **Small counts of 2020 are deliberately blurred.** Census adds random noise to protect privacy, so a single block can be wrong or impossible. State totals of people are exact. Add blocks up before using them.
- **Blocks, block groups and tracts have fewer tables.** Tables whose name starts with `PCT` or `HCT` stop at the tract, and `PCO` at the county.
- **`geocomp` other than `00` marks part of an area**, such as its rural part. Adding those to whole areas counts people twice. `decennial_numbers` gives whole areas only.
- **Voting districts (precincts):** each block names its own in `vtd`, in all three censuses, so any table of blocks can be added up to them by state, county and `vtd`. States choose whether to take part: Hawaii names none for 2020
  and Maine only part of its blocks (the rest of a county is then one line of level `700` with an empty `vtd`). The districts are those of the time of the census, not of a later election.
- **The 2020 redistricting file repeats the census.** Its tables `P1`, `P2`, `P3`, `P4` and `H1` have the figures of `P8`, `P9`, `P10`, `P11` and `H3`, and `P5` adds up `P18`. The loader proves that for every area and stores only what is new:
  voting districts and their parts. Asking it for a county gives an error that names the table to use.
- **Puerto Rico is included**, and the national totals (281,421,906 in 2000, 308,745,538 in 2010, 331,449,281 in 2020) are without it.
- **Medians do not add up** (table `P13`). A median of an area without people is NULL.
- Look the keys up first when writing your own query, as the two functions do; joining the value table by name reads all of it.
- `fact.decennial_dhc_value` is an older copy of two figures for states and counties. Do not use it: most of its rows are parts of areas.

## Detailed race, ethnicity and tribe groups of 2020
Counts for about 1,500 groups (Hmong, Lebanese, Navajo Nation and so on), from Census's Detailed DHC-A (people) and DHC-B (homes). Load with `research-db load-statistics population_groups --year 2020`.

| Table | One row is |
|---|---|
| `fact.population_group_count` | one line of a table for one group in one area: `figure` people (`T01`, `T02`) or homes (`T03` kind of household, `T04` owned or rented) |
| `fact.population_group` | one group: name, the heading it is printed under, its race codes, and whether it is a `regional` group such as "Central American" |
| `fact.population_group_line` | what a line counts: label, sex and ages |

- **Areas:** nation, states, counties, cities and towns, tracts, and tribal areas. Join `geoid` to `fact.decennial_area` for the name.
- **A missing row is not a zero.** A detailed group with fewer than 22 people in a county, town, tract or tribal area is not printed there (94 for a regional group; only Washington, DC, prints smaller ones, because it is also a state). A NULL is a count that Census withheld.
- **Larger groups get more detail.** People: every group printed for an area has `T01001`, and a large one also one of `T02001`, `T02002` and `T02003` (4, 9 or 23 age classes). Homes: exactly one of `T03001` to `T03004` and one of `T04001` and
  `T04002`, so look for the total in line 1 of whichever is there: `table_id LIKE 'T03%' AND line_no = 1`.
- **Never add up areas or groups.** Census adds noise to each count on its own, so counties do not add up to their state, nor groups to their region, and the homes in `T03` and `T04` usually differ. Take the printed line of the area.
  Only the lines of one table for one group and area add up.
- **Margin of error of people** (95 percent): 3 for a detailed group in the nation or a state, 11 in smaller areas, 50 for a regional group. A total that is printed with ages has a larger one.
- **"Alone" and "alone or in any combination" are separate groups.** People of several groups are counted in each, so shares do not add up to 100 percent. Hispanic groups exist once, for people of any race.
- "Afro Latino(a)" and "Garifuna" count as Hispanic when written in the question on Hispanic origin, and as Black and Some Other Race when written in the question on race. Hispanic answers to the race question count as Some Other Race.

```sql
SELECT a.name, c.figure AS people
FROM fact.population_group g
JOIN fact.population_group_count c USING (census_year, group_code)
JOIN fact.decennial_area a USING (census_year, geoid)
WHERE g.census_year = 2020 AND g.group_name = 'Hmong alone or in any combination' AND c.table_id = 'T01001' AND c.geoid LIKE '0500000US%'
ORDER BY c.figure DESC NULLS LAST LIMIT 10;
```

## Example: the ten counties with the largest share of people aged 85 and over
```sql
SELECT a.name, round((100 * (o.figure + w.figure) / a.pop100)::numeric, 1) AS percent
FROM fact.decennial_numbers('P0120025', 2020, '050') o JOIN fact.decennial_numbers('P0120049', 2020, '050') w USING (geoid)
JOIN fact.decennial_area a ON a.geoid = o.geoid AND a.census_year = 2020 WHERE a.pop100 > 0 ORDER BY percent DESC LIMIT 10;
```

Source: U.S. Census Bureau, Census 2000 Summary File 1, 2010 Census Summary File 1 (Urban/Rural Update) and 2020 Census Demographic and Housing Characteristics File. [Field list](../../inventory/fields/census.decennial.yaml)
