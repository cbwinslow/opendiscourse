# Find which data we hold on a subject

2026-12-31, `CLO-353`, first part; no schema change.

- `research-db find-dataset poverty county` names the datasets, fields, tables and guides that hold every word, with stored data told apart from plans and ideas. It reads the files of this repository only: no network, no database.
- When nothing holds every word it shows what holds the most of them and says so.
- "Stored" means that a field list names a table, or that a guide exists. How many rows this machine holds is for `research-db source-status`.
- Next: the 81,294 datasets that federal agencies list (`scripts/search_catalogs.py`) in a table of their own, with a page in the explorer. The table waits for the loader session's answer.
