# Design: one PostgreSQL database, compressed, with one file toolkit

Status: **draft, waiting for operator approval**. Decided already (operator, 2026-12-23): PostgreSQL is the only database and
TimescaleDB compression is to be used where it helps. Nothing here has been built or applied to the live database.

## Why
Everything must join in one place. The live database is 748 GB, and three raw tables that repeat JSON key names in every row
hold 396 GB of it (`stage.acs_pums_record` 286, `stage.fec_row` 76, `stage.cbp_row` 34).

## Measured (throwaway container, TimescaleDB 2.32.3 on PostgreSQL 17, contiguous samples from three places in each table)
| Table | Sample rows | Bytes per row now | Typed columns | Typed + compressed | Whole table, projected |
|---|---|---|---|---|---|
| `stage.acs_pums_record` | 138,873 | 2,327 | 920 | 247 | about 35 GB |
| `stage.fec_row` | 210,238 | 624 | 242 | 50 | about 5 GB |
| `stage.cbp_row` | 325,704 | 604 | 193 | 22 | about 1 GB |
| `fact.federal_award_year` (2024) | 295,226 | 748 | already typed | 132 | about 5.7 times smaller |

- Heap sizes exclude indexes. Projections scale a sample; PUMS covered 2006, 2014 and 2021 only.
- **Values:** all 674,820 JSON rows rebuilt from the compressed tables with 0 changed values; 0 differing award rows. A blank and
  a missing key both become NULL, so the design records each file's column list to tell them apart.
- **Speed, plain then compressed:** sum by agency 90 then 19 ms; join to 28,120 organisations 251 then 103 ms; one
  organisation's awards 0.7 then 6 ms. Small samples on a busy server: direction, not a benchmark.
- **Links:** a foreign key from a compressed table refused an unknown organisation; `ON CONFLICT DO UPDATE` worked.

## Limits found
- A unique key must include the partition column. `cbp_row` has no year column and needs one.
- The 702-column PUMS table drew a "row might exceed maximum size" warning. Split housing and person tables, and test every vintage.
- Zero-padded numbers (`PWGTP` "00010" in some years) were kept as text by the strict test. Use the Census data dictionary: numbers
  become numbers, codes with meaningful zeros stay text.
- TimescaleDB must be installed on the server and preloaded, which needs a restart. Its compression is under the Timescale License,
  free to self-host but not open source by the usual definition.
- Backups of a database with hypertables need the extension's restore steps. The restore drill must pass before any old table goes.

## Approaches
1. **Typed columns, compressed where large (recommended).** Smallest, and joins stay inside PostgreSQL.
2. **Typed columns only.** No add-on or restart; the three tables would be about 165 GB instead of about 41 GB.
3. **Keep JSON.** No work; stays 396 GB and slow.

## Design
1. **Portable by default.** Tables are ordinary PostgreSQL tables. A setting turns on compression when TimescaleDB is present;
   without it, the same code and queries run uncompressed. CI covers both.
2. **What is compressed:** large tables loaded once per year or cycle (PUMS, FEC rows, business rows, award years). **Not
   compressed:** people, bills, votes, organisations and other small, linked or often-updated tables.
3. **Safe replacement of each table:** build beside the old one; compare row counts and every value per file; run data checks and
   the restore drill; switch readers; ask the operator before dropping the old table.
4. **Retire `fact.acs_bulk_estimate` (105 GB)** after proving `fact.acs_table_row` holds the same values.
5. **File toolkit** (`files/`): open ZIP, gzip, CSV, fixed-width, XML, Excel and PDF the same way, with checksum and damage checks
   and streaming reads. Loaders move over one at a time, PUMS first. Originals stay under `DATA_ROOT`. Large uncompressed files
   may be stored as zstd, keeping the original checksum and verifying it after a round trip.
6. **Indexes:** of 182 foreign keys with no index, add only those a measured query or a parent delete needs; drop unused ones after
   a full cycle of loads and reports.

## Order
Toolkit and typed PUMS loader; FEC and business rows; awards after the current load; old Census table; index pass. FEC individual
donations belong to the other AI session, so `stage.fec_row` is agreed with it first.
