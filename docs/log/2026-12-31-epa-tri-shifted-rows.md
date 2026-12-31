# EPA toxic-release rows with a stray tab are repaired, and the checks see missing years and shifted columns

2026-12-31, CLO-359. No schema change. Nothing was loaded: 2025 has to be loaded again, and 1987 to 2024 for the first time.

**What was wrong.** EPA leaves a tab inside some values, such as a contact name. The reader goes by position, so in 23 of the
523,578 rows of 2025 every later value stood one or more columns along: latitude in the longitude column, `R` as industry code.
One facility (`47882WNSBR110IN`) has no county or district because of it. `epa-tri-complete` compares our count with our own count.

**Now.** `ingestion/shifted_rows.py` learns from all normal rows of a file what each column holds (yes/no, number, state, date,
e-mail, never blank) and tries every way of joining neighbouring pieces. A column is filled only when every way that fits agrees.
Tried on the kept 2025 ZIP: 20 rows repaired, 3 partly, 0 not. Left out in the three: a landfill's name, address, city and county
(two rows of file 3a), and part of one row of file 3c. The printed line stays in `payload`, and the file's note counts the rows.

- `epa-tri-years-listed` compares with EPA's own list of years, which every load now stores.
- `epa-tri-columns-line-up` looks for latitude in the longitude column and words as industry code in file 4 (one row for each
  facility). Read-only on the live data: 0.7 seconds, and it finds two facilities.
- A kept ZIP is used again only when EPA still lists its address; before, a revised year would have been skipped.
- Loading a year again replaces its rows, and no longer renames the kept ZIP.

**Not known.** Whether the industry-code rule suits years before 2006, and EPA's row totals of the 38 other years.
**Size.** 2025 takes 1.32 GB in the database from a 52 MB ZIP. At that rate all 39 years (2.47 GB of ZIPs) take about 62 GB; 806 GB is free.
