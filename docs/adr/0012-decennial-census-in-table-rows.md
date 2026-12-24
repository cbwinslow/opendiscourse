# ADR 0012: The full 2020 census as one row per area and table, compressed by table

Status: accepted 2026-12-24 by the overnight session, for the operator to review. No loader exists yet. Follows ADR 0010.

## Problem
We hold two numbers (people, homes) for states and counties of 2020. The Demographic and Housing Characteristics file (DHC) has 249 tables with 9,067 figures per area,
down to the census block, in 52 state files and one national file (13.5 GB zipped).

## Trial
The whole Vermont file (35 MB zipped, 34,474 areas, 24,611 of them blocks) was loaded into the trial server and compressed.

| Option | Rows | Before | Compressed | One table, all areas | One table, one area | Everything for one area |
|---|---|---|---|---|---|---|
| **A. A row per area and table (chosen)** | 5,586,810 | 1,538 MB | 54 MB | 8 ms | 1 ms | 46 ms |
| B. A row per area and file part | 689,924 | 1,199 MB | 51 MB | 43 ms | 2 ms | 5 ms |

Scaled by zipped size (382 times Vermont), A needs about 21 GB, and about 590 GB if it were never compressed. This is an estimate from one small rural state.
Each query was timed once. B's larger blocks of file parts may explain part of its slower table read.

A first run of A gave 78 MB. It was wrong: its table number was only the position inside a file part, so different tables shared a number.

## Decision
- **Option A.** The same size as B, and the same shape as `fact.acs_area_value`, so one way of asking serves both sources.
- **Load and compress in small groups of tables**, as ADR 0010 does. The uncompressed whole does not fit above the free-space floor.
- **Numbers are double precision, not whole numbers.** Some tables print decimals (median age).
- **A printed `.` means no figure** and becomes NULL. Zeros stay: 2,933,579 of the 5,586,810 Vermont rows are all zero, and that is a published answer.
- **Areas are their own table**, with summary level and geographic component, so the urban part of a state is never taken for the state.

## Consequences
- Blocks (summary level 100) appear in 14 of the 44 file parts; tracts in 42, block groups in 14. A missing table for a small area is a publisher limit, and the completeness check must know it.
- Without TimescaleDB the full file does not fit on this server; a stranger without it needs about 600 GB.
- To undo: the choice costs a reload from the retained files, nothing else.

## Still open
- Areas repeated between the national and state files: Vermont's 2,475 are equal in the four file parts compared (1, 4, 15, 44 of 44). The loader must prove it for every part and state before leaving one copy out.
- 2010, 2000 and the redistricting files (PL 94-171) are not measured.
- The licence terms are not read yet.
