# ADR 0011: Individual contributions as typed rows in million-line blocks, swapped in one cycle at a time

Status: accepted 2026-12-24. Carries out "one database" (operator, 2026-12-23) for FEC individual contributions; replaces the Parquet folder of ADR 0007.

## Problem
The FEC publishes itemized individual contributions for 24 cycles, about 300 million rows. It rewrites the recent cycles weekly, and a changed file moves every later line.
Readers must never see half a cycle or two versions of one.

## Options for the order of rows inside a block
Measured on real rows (3.4 million of 2012, 3 million of 2020), bytes per row compressed; about 210 to 250 uncompressed.

| Option | 2012 | 2020 | Small committee | Largest committee |
|---|---|---|---|---|
| A. A segment per committee | 65 | 63 | 1 ms | 1.1 s |
| **B. No segments, ordered by committee, date, record number (chosen)** | 60 | 62 | 3 ms | 0.5 s |

Sorting a whole cycle by committee first was not needed: each block keeps the lowest and highest committee of every thousand rows and skips the rest.

## Decision
- `fact.fec_individual_item`: every published column. `transaction_date` is a date; the printed text stays beside it only when it is not one. Amounts are `numeric(14, 2)`.
- `load_key` is the file number times 1,000 plus the block. A block is a million lines and one chunk; it is copied, compressed, compared with the file and committed on its own.
- A new publication gets a new file number and loads beside the old one. The last transaction proves that no `sub_id` repeats, marks the file complete and removes the
  old rows. `fact.fec_individual_contribution` shows complete files only.
- Lines that are not UTF-8 are read as Latin-1 (six lines of 2010).
- No link from contributors to people: the FEC gives them no identifier. Recipients join on `cmte_id`.

## Consequences
- A refresh needs room for both versions of one cycle: about 9 GB for 2020 with the archive.
- The backup leaves these rows out, because `load-fec-indiv` rebuilds them from the FEC.
- Finding a contributor by name reads everything. An index for that is a later decision.
