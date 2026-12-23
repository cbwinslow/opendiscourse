# Design: Census overhaul

Status: **approved by the operator 2026-12-23**, on the condition that nothing is ever loaded for only part of the country. See the hard rule
"Full coverage, always" in `AGENTS.md`; it overrides anything here. Replaces section 5.1 of `docs/TAKEOVER-PLAN.md`.
Within the approved storage design (`2026-12-23-postgres-only-storage-design.md`): PostgreSQL only, typed columns, compression where large.

## What the operator asked for
All years, all columns, every observation, and every area of the whole nation at every level; no duplicates; one neat set; load as published first, and derive
everything else in views or other tables.

## What is wrong today (measured 2026-12-23)
| Data | Problem |
|---|---|
| Survey answers (`stage.acs_pums_record`, 286 GB) | Every 1-year record is stored twice; JSON repeats column names in every row; 2000-2004, 2007 and 2008 absent |
| Area tables, full set (`fact.acs_bulk_estimate`, 105 GB) | 2021-2024 only, states and counties only, one row per number |
| Area tables, history (`fact.acs_table_row`, 2009-2024) | 65 of more than 1,100 published tables; nation, state, county, district only |
| Files on disk for 2021-2024 | Hold tracts, block groups, ZIP areas, cities and more; none of that is loaded. **About half of the tables were never downloaded**: 569 of 1,145 for 2021, 577 of 1,182 for 2022, 578 of 1,193 for 2023, 581 of 1,198 for 2024. Every race and origin table and all 39 Puerto Rico tables are among the missing |
| American Housing Survey (2001-2023 files on disk) | `stage.ahs_record` is empty: never loaded |
| 2020 Census | Two numbers per area (people, homes) |
| 2000 and 2010 Census | Not loaded |

### Evidence
- **Duplicates:** state files and the national file hold identical records (row hashes and headers) in every year compared so far.
  `meta/pums/dup-all.sh` compares every year that has both; results in `meta/pums/dup-results.txt`. No year is deduplicated without its own proof.
- **5-year survey files add no people except 2020.** 2018-2022 against the 1-year files, Wyoming, Vermont and Rhode Island: person and
  housing counts equal for 2018, 2019, 2021 and 2022. The 5-year file also carries 2020 respondents. It has a few extra columns
  (`PUMA10`, `PUMA20`, `WKW`) and its own five-year weights. Only three small states were compared.
- **No standard 2020 1-year file:** the publisher's 2020 folder holds the 5-year files and a note about the 1-year file.
- **1996-1998 survey files exist** for a few counties in Florida, New York and Oregon. 1999 holds only a note.
- **Block groups are the smallest area in the ACS files:** 242,336 of them and 85,396 tracts in 2022.

## Rules
1. **Raw first.** One table per published kind of file, with the publisher's column names and codes. No totals, recodes, imputations or corrections.
2. **Every published column.** A column absent in a year is NULL that year, and the file's own column list is stored, so "not asked" and "blank" stay distinct.
3. **Only two changes on loading:** published numbers become number types, and blanks become NULL. Codes stay text. Leading zeros dropped from
   numbers are recorded per column and year. Suppression and top-code markers in the ACS tables (such as `-666666666`) are kept as published.
4. **One copy of each observation.** Repeated files are skipped only after a record-by-record proof, and stay on disk.
5. **Everything derived is a view or a `mart` table:** labels, income groups, inflation adjustment, changes over time, district estimates.
6. **Proof before use:** row counts per file, every value rebuilt and compared, and weighted totals against the publisher's own.

## "Smallest rolls up to larger": true for counts, not for everything
- **Counts add up.** People, homes and workers in block groups sum to tracts, counties and states, apart from rounding.
- **Medians and percentages do not.** A county's median income cannot be computed from its tracts' medians.
- **Margins of error grow** when small areas are added, and many tables are not published for block groups.
- So load **every level the Census publishes**, and use the additions as a check instead of a replacement.
- The person records are the opposite trade: every answer about one person, but only located to an area of about 100,000 people (PUMA).
  Area tables give small places but only totals. Research needs both; neither replaces the other.

## Target
| Table | One row is | Years | Source |
|---|---|---|---|
| `fact.acs_pums_person`, `fact.acs_pums_housing` | one anonymous person / home | 2000-2024 (2020 from the 5-year file), plus the 1996-1998 county files | on disk except 1996-1998 |
| `fact.acs_table_row` (extended) | one table for one place in one release, all cells in order | 5-year 2009-2024, every table and every area level; then 1-year 2005-2024 except 2020 | 2021-2024 on disk; 2009-2020 to download |
| `fact.ahs_*` | one home and its related records, as published | 2001-2023, every second year | on disk |
| `fact.decennial_table_row` | one table for one place | 2000, 2010, 2020 | 2020 national file on disk; the rest to download |
| Census 2000 and 2010 person samples | one anonymous person / home | 2000, 2010 | to download |

`fact.acs_table_row` stays because its layout is right: 16 years in about 2.5 GB. `fact.acs_bulk_estimate` holds the same kind of data
one number per row and is replaced.

**Joining.** Area tables join by official place code (GEOID) to districts, awards, jobs, businesses and votes, always with the boundary year.
Person records join only by area and year, never to a named person. In 2000-2002 `PUMA` holds a state code and is not joined as an area.

**What this can answer.** Income, rent, housing cost, education, health cover and commuting for any place over 25 years; what a district
looks like beside how its member votes; whether federal awards reach poorer areas; questions no published table covers, from person records.

## Size
| Step | Download | Database (estimate) |
|---|---|---|
| Person and housing records | none, except the small 1996-1998 files | about 25 GB compressed, about 90 GB before compression |
| Area tables 2021-2024, all levels | about 50 GB (complete packages) | to be measured by the pilot |
| Area tables 2009-2020, all levels | about 140 GB | to be measured by the pilot |
| Housing survey | none | small, unmeasured |
| Censuses 2000 and 2010, and the rest of 2020 | unmeasured; preview first | unmeasured |

One 2022 release is 28 GB as text, and four sample files shrank to about a third with zstd, so the 16 releases may take 150-250 GB. That is a
guess until the pilot. Free now: 937 GB, floor 300 GB. Replacing the two old tables would return 391 GB.

### Measured 2026-12-23 (the size pilot)
The complete 2022 package holds all 1,182 tables: 12.3 GB zipped, 48.4 GB as text. Fifteen tables spread over the list (1.35 percent of the text, 4.6
million rows, every area) were loaded in a throwaway database. Sizes with indexes, scaled to the whole year:

| Layout | 2022 | 16 years, if alike |
|---|---|---|
| Today's `fact.acs_table_row` (long identifiers in every row) | 225 GB | 3,600 GB |
| Short keys, `double precision` lists | 159 GB | 2,500 GB |
| Short keys, whole numbers in `integer` lists | 101 GB | 1,600 GB |
| Short keys, TimescaleDB compression (by table, in place order) | 28 GB | 450 GB |

- **Decision:** only the compressed layout fits (693 GB free, floor 300 GB, and the two old tables return about 390 GB). So compression (plan 5.3) comes **before**
  the area tables. The scaling is an estimate from 15 tables; load 2022 completely and measure again before the other years.
- Reading one table for all counties took 0.2 seconds compressed, and all tables of one county 0.03 seconds.
- Values need `double precision`: some totals exceed an integer and medians have decimals.

## Order
1. Person and housing tables, 2000-2024. Proof, then ask before dropping the old table.
2. American Housing Survey, already downloaded and never loaded.
3. The full 2022 area release first, every table and level for the whole nation; measure size and speed before the other fifteen.
4. Area tables 2021, 2023, 2024, then 2009-2020 newest first. Prove 2021-2024 equal the old table, then ask before dropping it.
5. Census 2000, 2010 and 2020 tables, then their person samples.
6. 1-year area tables.
7. Dataset guides from the publisher's documents, ready-made views, and data checks for each table.

## Alternatives rejected
- **Keep JSON, remove repeats:** still about 143 GB, slow, and every number is text.
- **All text columns:** the most literal copy, but every calculation needs a conversion. The value-by-value proof gives the same assurance.
- **Only some states, areas, tables or a sample:** forbidden by the operator. Every level is loaded, not only the smallest.

## Approved downloads
`research-db download-census acs5_areas --year N` keeps the complete national packages: about 140 GB for 2009-2020 and 50 GB for 2021-2024,
which replaces the half-complete 2021-2024 set. It refuses a folder that leaves out any part of the country.

## Needs the operator
- Nothing more for dropping `stage.acs_pums_record` and `fact.acs_bulk_estimate`: approved 2026-12-23, each only after its proof and a test restore.
- A PostgreSQL restart to install compression.
