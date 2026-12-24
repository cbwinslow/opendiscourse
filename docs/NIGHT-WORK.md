# Night work, 2026-12-24

The operator asked for a task list to be worked through while they sleep, without waiting on long loads, with judgement calls recorded for review.
Work the first open item that is not blocked. Update this file in the same commit as the work.

Rules for the night: nothing on the "needs a yes" list in `TAKEOVER-PLAN.md`; no large disk reads while a backup, restore test or load runs; new sources must be
official government files (anything else is written up as a question); every loader ships with typed tables, tests, a field list, checks and a guide.

## Running by themselves

| Unit | Doing | Log |
|---|---|---|
| `od-census-finish` | Full restore test | `journalctl --user -u od-census-finish` |
| `od-area-tables-2022` | Waits for the test, then loads and checks the 2022 area release | `meta/area-2022.log` |
| `od-merge-295` | Merges the donations code once GitHub has a Mac machine | `meta/merge-295.log` |
| `od-donations` | Waits for the area checks, then loads every donation cycle | `meta/donations.log` |
| `od-billtext-backfill` | Older bill text and bills | `journalctl --user -u od-billtext-backfill` |

## Tasks

- [ ] 1. Loaders for the national datasets that are downloaded but not loaded: poverty and income (SAIPE), health insurance (SAHIE), building permits,
      voting survey (CPS), government finances, house prices (FHFA), regional economy (BEA), population by age.
- [ ] 2. FRED: more official national and state series, full history.
- [ ] 3. Known gaps: 18,012 lobbying filings, bill text of the 108th Congress, runs marked "running" that ended long ago.
- [ ] 4. Security warnings: `orjson`, `pillow`.
- [ ] 5. `check-data` in the daily monitor; award totals for 2007-2011 and 2021 as checks.
- [ ] 6. A guide for every loaded dataset, and an index page that links them.
- [ ] 7. Donors page reads PostgreSQL and shows totals with and without memo rows (switch on after the full load).
- [ ] 8. Loaders onto `files.py`, one at a time.
- [ ] 9. New official sources, by value: county jobs and pay (QCEW), IRS county income and migration, school districts, FEC official election results.
- [ ] 10. After the restore test passes: record the three results and drop `stage.acs_pums_record` (approved 2026-12-23).

## Decisions made without asking

| Decision | Why | Undo |
|---|---|---|
| Merge the donations code before the area load instead of after | The area load had not started, so the code cannot change under it | Revert the merge |

## Questions for the operator

None yet.
