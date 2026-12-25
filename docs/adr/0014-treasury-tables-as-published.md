# ADR 0014: One typed table for each table the Treasury publishes, in a schema of its own

Status: accepted 2026-12-25 (made while the operator was away; open to review). The loader is written; the full load has not run yet.

## Problem
Fiscal Data, the Treasury's open data service, has 56 datasets with 192 tables: 186 with data behind an address, 19.2 million rows. They range from 5 rows to 3.6 million and from 5 columns to 225. The project loads every
published table, and the operator does not want a database of countless tables that nobody can find their way in.

## Measured on 2026-12-25
The catalogue `https://api.fiscaldata.treasury.gov/services/dtg/metadata/` describes every table and column. All 135 tables of at most 10,000 rows were downloaded and checked:
- The 186 tables have 146 different sets of columns, so putting equal ones together saves 40 tables at most.
- `record_fiscal_*` and `record_calendar_*` (year, quarter, month, day) follow from `record_date` in all 1,136,478 cases. They are often half of the columns.
- A missing value is the word `null`. No row is repeated.
- The CSV form puts an apostrophe before a value that starts with a minus sign (`'-97`), in text too; the one table looked at as JSON has no apostrophe.
- Four columns hold something else than their declared type: `*` in `mspd_table_2` (`debt_held_public_mil_amt`, `total_mil_amt`), whole dates in two columns declared as years.
- The row counts in the catalogue are a little old (7 of 135 differ from what arrives). `total-count` in each answer is the count to check against.
- A page holds at most 10,000 rows, and late pages of a long table are slow (15 seconds for page 300), so long tables are read one year at a time.

## Options
| Option | For | Against |
|---|---|---|
| A. One long table (table, row, column, value) | One table | 410 million rows without types; every question needs a pivot |
| B. One table with a JSON column | Little code | Against the project's rule for tabular files; no types, no column comments |
| C. Only the best-known tables | Small | Against the rule of full coverage |
| **D. A typed table for each published table, made from the catalogue (chosen)** | Real types and the Treasury's own names and definitions; one loader for all | About 190 tables |

## Decision
- **A schema named `treasury`** keeps them apart from `fact`. Names are the last part of the address; the ten that are longer than 50 letters get a short name written in the catalogue file, so none is cut at PostgreSQL's 63.
- **Equal tables are not put together.** It would save few, and a table named as on the Treasury's site is easier to find.
- **A reader finds the way through a list:** `treasury.published_table` (dataset, title, what a row is, first and last date, row count, address) and `treasury.published_column` (meaning, unit). The definitions are also the
  comments of the tables and columns.
- **A saved copy of the catalogue is part of the code**, and the migration carries its own fixed statements. A check compares the copy with the live catalogue: a new table or column is reported, never ignored. A load stops at a
  column it does not know.
- **The calendar columns are left out** where the loader has compared each one with `record_date`; it stops at the first that differs. Tables without `record_date` keep all columns.
- **JSON is the form to fetch.** Each table and year is one kept file with the count the service gave; a year is replaced when its file changes.
- **Values as published.** `null` is empty. A column that holds words or dates against its declared type is stored as what it holds (`STORED_AS` in the loader).
- **An asterisk is not an amount.** Four tables of the monthly debt statement print `*` or `(*)`, which their notes explain as less than $500 thousand. The amounts stay numbers, so they can be added up; these are empty,
  and a column `marks` says which column printed what.
- **Rows carry no file reference of their own.** `treasury.table_file` names the kept file of each table and year; a reference in each of 19 million rows would repeat it.

## Left out, and named in the charter
Six catalogue entries have no data behind an address: four lists of discontinued tax credit bond rates, and the Combined Statement and the Account of Receipts and Expenditures (1793-1890), which are documents.

## Consequences
- About 190 more tables, two of them lists. `fact` does not grow.
- Of the 51 tables with more than 10,000 rows, five places in each were sampled on 2026-12-25; five tables broke their stated types and have rules now. The full load still has to prove the rest: it stops a table at a value it cannot explain.
- A figure the Treasury corrects in an older year without changing the row count is only found with `--everything`.
