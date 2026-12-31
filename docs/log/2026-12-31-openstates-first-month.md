# The first month of a large OpenStates table is compared in seconds again

2026-12-31, CLO-329, issue 444. No schema change.

- The first live load of the votes hung for 33 minutes on marking gone rows, and was stopped. Nothing was stored: a month is one transaction.
- Cause: a table filled a moment ago has no statistics, so PostgreSQL expected one row and compared each row with the whole month. The full trial did not show it, because that step was changed in the review of #477, after the trial.
- The loader now measures the table after filling it and never joins row by row. A test loads four months of 40,000 rows with a limit of 10 seconds a step.
