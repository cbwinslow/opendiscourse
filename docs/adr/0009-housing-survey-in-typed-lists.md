# ADR 0009: American Housing Survey records in typed lists

Status: accepted 2026-12-23.

## Problem
The survey has 58 published samples from 1973 to 2023. A home record holds 263 to 2,290 columns, and the 1997-2023 home files alone use 4,076
different names. PostgreSQL allows 1,600 columns per table and about 8 KB of fixed-size values per row.

## Options
| Option | For | Against |
|---|---|---|
| A. One wide table | Plain column names | Impossible: over the column and row limits |
| B. One or more tables per file | Plain column names | Over 150 tables, the widest split in two; a new release needs a migration; queries across years need a union |
| C. One row per value | Any column, simple | Billions of rows, each repeating the keys |
| D. JSON per record | Flexible | Repeats every name in every row, no number types; ruled out for new tables |
| **E. Two typed lists per record plus a table of names (chosen)** | Three tables for all years; numbers stay numbers; no migration for a new release; one column of one year reads in under a second | A reader needs `fact.ahs_values(...)` or a view to see names |

`fact.acs_table_row` already stores the published area tables this way.

## Consequences
- Views with plain names can be built for the questions people ask most, without touching the stored records.
- A column that was not in a file has no row in `fact.ahs_column`; a blank answer is NULL in the list.
- Measured: the 1995 national file, 331 MB as text, takes 80 MB; 1997, 202 MB, takes 146 MB.
