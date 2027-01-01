# The website has a page that says what is loaded and what is loading

2027-01-01, no Linear issue yet, no schema change.

- **What is loaded** (top bar, `/progress`, data from `/api/progress`) shows the loads running now, how many years or tables of a source are in, every source with its last load and its
  checks, and the loads of the last 24 hours. It reads again every minute and only reads.
- "6 of 39 years" comes from an optional query, `parts`, beside a check in `inventory/checks.yaml`. EPA toxic releases and the decennial census have one. Add one where a source arrives in parts.
- The build list (`inventory/build.yaml`) is not used for this. It knows a load only by its exact command, so it reported 0 of 20 years of federal awards while those tables are full.
  They were loaded per family (`--family contracts`, then `assistance`), which the list does not recognise, so `research-db build` would start them
  again. That loader then sees that the year is held; whether every loader does was not checked. Not fixed here.
- Measured on the live database on 2027-01-01: 80 sources; 37 passed their checks, 12 were loaded again since, 4 have checks that found problems, 1 a check that could not run, 1 a failed last load, 25 have had no check.
- Not done: a load that waits for its turn is not shown, because the database does not know of it.
