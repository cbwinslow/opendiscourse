# ADR 0016: One set of tables for every BLS time series

Status: accepted 2026-12-26 under the operator's standing instruction to decide and record. Not built yet.

## What BLS publishes
`download.bls.gov/pub/time.series/` holds 71 folders, 60.6 GB, listed on 2026-12-26. 66 are surveys with the same three kinds of file:

| File | Content |
|---|---|
| `xx.series` | one line per series: ID, codes, often a title, notes, first and last period |
| `xx.data.*` | series, year, period, value, notes; some folders split the values by subject and repeat them |
| `xx.<code>` | what each code means |

Estimated from the first lines of each file: 190 million series and 530 million values. Two thirds of the bytes are workplace injuries. The code columns have about 180 different names; most occur in one survey.
Twelve folders also have `xx.aspect` (such as standard errors). Two old bargaining surveys have other value columns.

In job openings (`jt`) and consumer prices (`cu`) the values were compared in full: 3.9 million lines are 2.1 million different values, and no repeated value differs. In `jt` one file holds everything; in `cu` none does.

## Options
| Option | For | Against |
|---|---|---|
| A. A table per survey | Plain columns | 66 pairs of tables, each a migration |
| B. One table with all 180 code columns | Plain columns, one place | 170 are empty in any row; a new code needs a migration |
| **C. One table, codes in a list, names of the positions beside it (chosen)** | One loader, one guide, a new survey needs no migration | A filter on a code needs the position, so a function looks it up |
| D. JSON per series | Flexible | The names repeated 190 million times; ruled out by `AGENTS.md` |

## Decision
1. `fact.bls_survey`, `fact.bls_code_column` (survey, position, name), `fact.bls_code` (survey, name, code, text, other columns), `fact.bls_series` (number, ID, title, codes, notes, first and last period) and
   `fact.bls_value` (series number, year, period, value, notes). Aspects go to `fact.bls_aspect`.
2. Series numbers follow the order of the IDs inside a survey, and each survey has its own range. The two large tables are compressed where TimescaleDB is installed.
3. Every value file is read. A value printed several times is stored once; if two copies differ, the load of that survey stops.
4. A published `-` is a missing value: NULL, with its note. It is never zero.
5. A survey is loaded or replaced as a whole in one transaction, and compared with the files before it counts as loaded.
6. `fact.local_unemployment` stays until `la` is loaded and proved equal; then one of the two is retired, with the views that use it.

## Open
- Sizes in the database are not measured. Try `jt`, `cu` and `ce` first, then one injury survey, before the rest.
- The first line of `cc.series` runs into the second; the reader has to handle it by name, not by guessing.
- The bargaining surveys (`bg`, `bp`) need their extra columns kept.

## To undo
Drop the tables. The files stay.
