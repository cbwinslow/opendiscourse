# The first month of a large OpenStates table is compared in seconds again

2026-12-31, CLO-329, issue 444. No schema change.

- The first live load of the votes hung for 33 minutes on marking gone rows, and was stopped. Nothing was stored: a month is one transaction.
- Cause: for the condition `gone_month IS NOT DISTINCT FROM NULL` PostgreSQL expected one row, although it held for all 1.2 million, and compared each row with the whole month. The full trial did not show it, because that step was changed in the review of #477, after the trial.
- The loader now never joins a month row by row. A test loads four months of 40,000 rows with a limit of 10 seconds a step.
