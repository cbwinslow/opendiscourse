# The 2000 census load accepts that parts of block groups on tribal land have no detailed tables

2026-12-31, CLO-293. No schema change; one level added to `not_in_states` in `inventory/census_2000.yaml`.

- The load stopped at part 12 of 39 with 171 of 286 tables held: 1,221,530 lines where the area lists promised 1,227,611.
- The missing 6,081 are exactly the areas of level 154 (state, county, tract, block group, tribal area). The Census prints no detailed (PCT) table for them, in the state files or the national one. Blocks (101) and block groups (091, 150) were known to be left out in the same way.
- Every state file was compared with its area list for parts 12 and 36: nothing else is missing and no line is extra. The lines of parts 12 to 39 were counted as well.
