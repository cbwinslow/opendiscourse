# ADR 0010: Every ACS area table in short-keyed rows, compressed by table

Status: accepted 2026-12-24. Extends ADR 0006 (one row per table and place, numbers in lists) to every table and every published area.

## Problem
One release has about 1,180 tables for up to 619,000 places. In the layout of `fact.acs_table_row` the 2022 release needs 225 GB and sixteen releases do not fit.

## Options
| Option | 2022 (scaled from 15 tables) | For | Against |
|---|---|---|---|
| A. Keep `fact.acs_table_row` | 225 GB | Nothing new | Does not fit; TimescaleDB refuses a table that is already partitioned |
| B. Short keys, ordinary table | 159 GB | No extension | Sixteen releases would take 2.5 TB |
| **C. Short keys, TimescaleDB compression (chosen)** | 28 GB | Fits; fast by table and by place | An extension, one restore worker, a licence to note |

## Decision
- `fact.acs_area_value (table_key, area_no, estimates, margins)`. `fact.acs_area_table` and `fact.acs_area` say what the keys mean.
- **`table_key` holds release, window and table number** (`202250017` is release 2022, 5-year, table 17), so one-year releases can share the table later.
- **A chunk is 10 consecutive keys**, one group of tables. Each group is copied, compressed, compared with the files and committed on its own. The
  uncompressed copy never exceeds one group, and an interruption loses at most one. A chunk per year would hold about 159 GB before compression.
- **Values exactly as published**, including negative markers such as `-666666666`. `fact.acs_table_row` turned those into NULL.
- **Places are their own table**, not rows of `core.geography`: the list has 619,000 entries, many of them parts of places. Join by `geo_id` and release.
- **No foreign keys on the value table.** The loader takes both keys from their tables and proves each value; a data check looks for strays.
- **Portable.** The migration makes ordinary tables. `repositories/compression.py` compresses them where TimescaleDB is loaded; `TABLE_COMPRESSION=off` keeps
  them ordinary. The same tests run both ways.

## Result (2026-12-24)
All 1,182 tables of 2022: 384,423,336 rows, 20 GB compressed, 131 GB before. The load took 4 hours 50 minutes beside other work, and its three checks passed.

## Consequences
- The nightly backup leaves out these rows, and the list of loaded tables with them, so a restored database reloads them from the retained files.
- A dump with compressed tables restores with one worker, between `timescaledb_pre_restore()` and `timescaledb_post_restore()`.
- `fact.acs_table_row` and `fact.acs_bulk_estimate` stay until their replacement is loaded and proved.
- TimescaleDB's compression is under the Timescale License: free to self-host, not open source by the usual definition.
