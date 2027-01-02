# Every loaded source is refreshed by a daily job, not only Congress

2027-01-02. Linear CLO-319. No schema change.

`research-db refresh-sources` reads `refresh_days` in `inventory/build.yaml` and loads again what is due, most overdue first, and starts no new load after 6 hours.
It leaves Congress to `refresh-congress`, never starts a source that is not loaded, and never fills in old periods.

Problems found while checking that a scheduled load really fetches:

- Six steps (misconduct, EPA facilities and cases, FBI crime, CDC mortality, CDC PLACES) read their kept file again. They now pass `--refresh`.
- FBI crime stopped at a fixed month, December 2025, while the FBI's file says its data runs to December 2026. The end is now the last finished month.
  Its loader also read the key only from the shell, not from `.env`, so a timer would have failed.
- EPA drinking water: an unchanged download left a second copy that would have stopped every later download.
- Federal awards followed a fixed fiscal year, 2026. They now follow the calendar. The step is split into contracts and assistance, which is how
  they were loaded; `build` had listed all 85 GB as still to do.
- `runs prune` deleted old command history, including the only record that a yearly load had run. The newest complete run of each command now stays.

Tried on the live database: `--only treasury-rates --only financial-disclosures` loaded both 2026 files and reported both 2027 files as waiting (404).
Corrections are safe: they cover OpenStates people, which this job does not load.

Not done: dbt marts are not rebuilt after a refresh. `dataset-lists` has no recorded run, so it is named as not loaded.
FARA, EPA toxic releases and CBO are loaded but not in the build list, so they are not refreshed yet.
Not checked: the FBI service answered 503, so the later end month is untested against it. `--year 2026` in three `load-statistics` steps and
2025 for CDC PLACES are the publishers' edition labels, not stale years; `tests/test_refresh_sources.py` lists them.
