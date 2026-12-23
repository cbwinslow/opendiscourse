# Takeover plan: start here

Updated 2026-12-23 (about 08:30 UTC) for a Claude session starting with an empty context. It holds the operator's goals and decisions, the
exact state, and the ordered work. Read this file and `AGENTS.md`; that is enough to start. **Do not read `docs/PROJECT-STATE.md` whole
(212 KB)**: read its first 40 lines and search the rest. Keep section 4 and 5 current as work finishes; delete what is done.

## 1. What the operator wants

- One reusable, portable codebase that a think tank or non-profit can clone and run to download, load, refresh, check and report on US
  political and public data: politicians, people, businesses, bills, votes, money, states and districts, at federal, state, local and
  country level, joined by official identifiers.
- Complete data: every year published, back to 2000 or earlier, and every useful field. Usable for research, not "garbage".
- Clean types, correct joins, fast queries, small storage. Organised, reusable functions and classes. Alembic, models, dbt, field lists and
  `inventory/build.yaml` always updated together.
- Validation in every load, and logging, errors and progress in one command center.
- Documentation of every dataset, based on the publisher's own documents.
- Be proactive: fix what is in reach. Keep usage low (the operator is on a $20 plan): short outputs, no needless reading, no agents or
  workflows unless asked.
- Replies: plain language, answer first, what happens next last. See "Talking to the operator" in `AGENTS.md`.

## 2. Decisions already made (do not reopen)

| Decision | Detail |
|---|---|
| **PostgreSQL is the only database** | No Parquet tier, ClickHouse or DuckDB store. DuckDB may be used inside a loader. ADR 0007, last amendment |
| **Storage design approved** | `docs/superpowers/specs/2026-12-23-postgres-only-storage-design.md`: typed columns, TimescaleDB compression for large yearly tables, optional for cloners |
| **Claude owns the whole project** | Gemini/Antigravity has finished and all its work is merged. Keep and reuse it wherever it fits these decisions |
| **FEC individual donations move into PostgreSQL** | Phase 10C wrote Parquet under the older plan |
| Official government votes come first | Voteview only for votes before 1989/1990 and for ideology scores |
| FEC `pas2` data stays loaded and published | Approved |
| House trades link by seat and filing date | Only where exactly one member fits and the last name does not contradict |
| Original files are kept as published | Under `DATA_ROOT`, with checksums; copied to Google Drive `backups/opendiscourse` |
| Free hand on code and structure | "Make it yours." Merge own PRs when checks are green |

**Approved 2026-12-23, no need to ask again:** delete `stage.acs_pums_record` and `fact.acs_bulk_estimate`, each only after (1) its replacement is loaded,
(2) every row and value it holds is proven present in the replacement, and (3) a test restore from backup works. Record all three results in
`docs/PROJECT-STATE.md` before the drop. If any check fails or cannot be run, keep the table and tell the operator.

**Still needs a yes from the operator, each time:** restarting PostgreSQL or installing TimescaleDB on the live server; deleting the
JSON stage tables or the Parquet folder; deleting their files; spending money;
new accounts or keys; non-government or licensed sources; moving Docker (about 80 GB, needs downtime).

## 3. Rules that are easy to miss

- Never print secrets; name keys only. Never send personal details to outside services.
- Do not restart the server or PostgreSQL while loads run. Stop only programs this project's sessions started.
- Blocked unless the operator asks for that exact action: `createdb`/`dropdb` on anything but `mlb_test`, and destructive `psql` against
  `mlb`. For experiments use a throwaway container with no network, and remove it after.
- Never name-match people. Measure how often a new join rule is wrong before using it.
- Rebuild a mart with `research-db build-marts --select <name>`; never replace a table without its dependants.
- Conflicts in `docs/PROJECT-STATE.md`: keep both entries, and check that no `<<<<<<<`, `|||||||` or `>>>>>>>` line remains.
- Commands over two minutes go in the background; long loads run as `systemd-run --user --unit=od-...`.
- Live database: `postgresql:///opendiscourse?port=5434` (PostgreSQL 17, Alembic head `e7a2d5c9b364`). Use `timeout` and `</dev/null`.

## 0. Pick up here (2026-12-23, 08:30 UTC)

The survey loader (5.1) is written and tested in PR #285. **Nothing is in the live survey tables yet.** Do these in order:

1. **Check the merge:** `gh pr view 285`; `journalctl --user -u od-merge-285 -o cat -n 5`. It merges itself when the macOS job passes. If GitHub cancelled that
   job for lack of a machine, the script reruns it up to five times. If it stopped, read why and rerun `meta/merge-pr.sh 285 COMMIT` as a user service.
   Make sure `~/workspace/opendiscourse` is on `main` and up to date.
2. **Give the running loads the new migration** before applying it, or they refuse to start: copy
   `migrations/versions/b3f8d1a6e247_survey_records_typed.py`, untracked, into `od-wt-loads` and `od-wt-cbp`.
3. **Load the years**, two jobs side by side, newest first (the first run applies the migration; let its first year begin before starting the second):
   `systemd-run --user --unit=od-survey-a ~/workspace/data-lake/opendiscourse/meta/survey-load.sh 2024 2022 2020 ...` and `od-survey-b` with the other years.
   It runs from `~/workspace/od-wt-pums`; keep that folder until the loads end. A loaded year is skipped, so a rerun continues. 2020 took 10 minutes in
   the trial. `rc=2` means loaded exactly as published, but a publisher total differs: look at it.
4. **Check:** `research-db check-data --only census.acs_housing_archive --slow`.
5. **Prove the old table is contained in the new ones** (reads only, hours; run as a service with the Python in `od-wt-pums/.venv`):
   `meta/pums/prove_old_table.py OUTPUT 2005 2006 2009 ...` for the years the old table holds: 2005, 2006, 2009-2019, 2021-2023, and six state files of 2024.
   Written but **never run**: try one year first. Every line must say `PROVEN`.
6. **Test a restore from backup**, record all three results in `docs/PROJECT-STATE.md`, then drop `stage.acs_pums_record` (approved, section 2).

**Small fixes waiting:**
- `files.py` `_kind()` rejects government finance archives of 1992 and 1994-2000. They start with `MZ` (self-opening Windows archives) but open as ZIP:
  accept them when `zipfile.is_zipfile` is true, add a test, then rerun those years. `od-extra-files` runs from `od-wt-pac-fix`, which needs the fix too.
- Government finances 2004: a file answers 404; cause not known. Building permits 1984 and poverty and income 2006 and 2008 failed for
  passing reasons; `od-extra-files` tries them again by itself. `grep FAILED` in its journal shows what is left.
- `od-billtext-backfill` had logged nothing since 07:43 UTC: check that it still moves.

## 4. State on 2026-12-23

### Code
- `main` holds everything through #278, including all of Gemini's work: #277 (bill citations as a table, faster explorer), #279 (state
  legislator, governor and state bill pages) and #280 (individual donations, Parquet).
- #281, #282 and #284 are merged; #285 (typed survey tables) merges by unit `od-merge-285`. Units `od-merge-283`, `od-merge-284` and `od-merge-queue` show as failed:
  #284 did merge and only its last step failed; the other two were not looked into.
- **Folders:** work in `~/workspace/opendiscourse` on a branch, merge by PR, then go back to `main` before stopping, because the scheduled jobs run from it.
  Remaining worktrees only carry running loads; remove each when its load ends: `od-wt-loads` (lobbying, bill text), `od-wt-cbp` (`od-bills-retry`),
  `od-wt-pac-fix` (Census downloads), `od-wt-pums` (survey loader). `od-wt-govinfo-fix` ran the survey profile, which is finished: check it for unsaved work, then remove it.
- Unit `od-extra-files` downloads the extra datasets (`meta/extra-files.sh`); each still needs a loader, checks and a dataset guide.
- Merge with `meta/merge-pr.sh NUMBER COMMIT` (as a user service). #281 merged while its macOS job was cancelled for lack of a machine; the
  script now refuses anything but five passed test jobs.
- Award totals for 2007-2011 and 2021: unit `od-award-totals` writes `meta/award-totals.txt`; compare with USAspending (contracts plus IDVs) and
  add those years to the `awards-match-publisher` check.
- A macOS check that "fails" with zero steps means GitHub had no free machine: rerun it.
- Older open PRs #107, #129, #258 and many unmerged `origin/archive`, `docs` branches: review, salvage or close.

### Running loads (user services; `journalctl --user -u NAME -o cat -n 5`)
| Unit | Doing | Runs from |
|---|---|---|
| `od-lda-backfill` | Lobbying filings, 2013 now, back to 1999 | `~/workspace/od-wt-loads` |
| `od-billtext-backfill` | Bill text 2012 back to 1993 | `~/workspace/od-wt-loads` |
| `od-bills-retry` | 29 failed Congress.gov records; waits for bill text | `~/workspace/od-wt-cbp` |
| `od-raw-backup` | Original files to Google Drive; ends with a full check | script in `meta/` |
| `od-census-areas` | Every ACS area release; 5-year 2019-2024 done at 08:20 UTC | `~/workspace/od-wt-pac-fix` |
| `od-extra-files` | Smaller national datasets | `~/workspace/od-wt-pac-fix` |
| timers | Congress refresh 05:15 UTC, monitor 06:30 UTC | main checkout |

A new migration on the live database must also be copied, untracked, into `od-wt-loads` and `od-wt-cbp`, or their loads refuse to start.

### Data
- Loaded: awards 2007-2026, all years (2012-2025 compared and within 1 percent; 2021 assistance and 2007-2011 not yet compared); votes 1989/1990 to
  now; House trades 2014-2026 (58,320 trades); survey tables 2009-2024; jobs by district 2002-2024; court case index 2000-2026.
- Data checks: 12 in `inventory/checks.yaml`. Only open warning: 64 trade dates that members wrote wrongly on their own forms.
- Space: 920 GB free on the data disk (floor 300), 136 GB on the system disk. Database about 750 GB.

### Findings not yet fixed
1. `stage.acs_pums_record` (286 GB) holds every 1-year survey record **twice** (national file plus state files). No report uses it.
2. FEC individual donations (`ingestion/fec_indiv.py`, 40,197,218 rows for 2026): unreadable dates and amounts become blank without keeping the
   printed text, amounts are floating point, bad bytes are replaced, extra fields are cut off. Only 2026 is loaded, outside PostgreSQL.
3. Live award marts still hold an old 200-award sample.
4. `orjson` 3.13.0 (through the `dlt` package) has open security alerts, one critical; no fixed version was listed. Our code does not import it.
   Check for a fix, or drop `dlt` if it is barely used.
5. 182 of 323 foreign keys have no index on the referencing column; `acs_bulk_estimate_lookup_idx` (24 GB) shows no use.

## 5. Work, in order

### 5.1 Census survey records (PUMS) as typed tables
- **Read `docs/superpowers/specs/2026-12-23-census-overhaul-design.md` first.** Approved 2026-12-23 with one condition: the
  whole country and every record, never a part or a sample (hard rule in `AGENTS.md`). It widens this item to all Census data: every area level and table, the housing survey (downloaded, never loaded) and the 2000/2010 censuses.
- Unit `od-census-areas` downloads every ACS area release 2009-2024 (script `meta/census-areas.sh`). After it: load all of 2022 first.
- **Proven 2026-12-23:** state files hold exactly the same records as the national file in all 34 pairs (every year that has both, 2005-2024). Load the national files plus Puerto Rico.
- **Built (PR #285):** `research-db load-survey-records --year N`, `ingestion/survey_records.py`, guide `docs/datasets/census.acs_housing_archive.md`. Real years
  2000, 2003 and 2020 loaded in a throwaway database with every value equal; all 1,092 publisher totals of 2003 matched. Next steps are in section 0.
- **2020 does have a one-year file**, with experimental weights: it is used for the states. Puerto Rico 2020 comes from the 2016-2020 file with five-year weights.
- Still to do after that: the 1996-1998 test counties, then the American Housing Survey (step 2 of the design), then the area tables starting with 2022.
- The 5-year files (about 770 GB as CSV) are downloaded and not loaded. They repeat the 1-year records, except
  that Puerto Rico's 2020 records exist only there; the survey loader takes those. Ask before loading more.
- Then drop the old table once the three checks in section 2 pass. It should go from 286 GB to an estimated 18 GB compressed, plus the added years.

### 5.2 FEC individual donations in PostgreSQL
- Keep from Phase 10C: `FecBulkClient`, the connector's download and resume code, `mart_member_fec_committees` (6,277 rows, 1,534 members), the
  API route, the MCP tool, the "Individual Donors" page, the legal notice (52 U.S.C. 30111(a)(4)) and leaving memo items out of sums.
- Replace: the Parquet writer with `fact.fec_individual_contribution`, partitioned by cycle, `numeric` amounts, real dates **plus the printed
  text when it cannot be read**, indexed by committee and cycle. Replace `web/cold_fec.py` with a normal query and rename "cold tier" on screen.
- Load all cycles 1980-2026. Preview the size first and stay above the 300 GB floor; load after 5.1 frees space, or compressed.
  Compare each cycle with the FEC's published totals. Then ask before deleting `raw/cold/fec_indiv` (1.3 GB); its source ZIP stays.

### 5.3 Turn on compression
- When the big loads are done, ask for a short restart, install TimescaleDB 2.32.3 for PostgreSQL 17 and preload it. Turn telemetry off.
- Write one helper that compresses a table if the extension exists and does nothing otherwise; test both in CI.
- Measured on samples, bytes per row: survey 2,327 to 247; FEC 624 to 50; business 604 to 22; awards 748 to 132; no value changed. A unique key
  must include the partition column. Order rows for compression by the columns people filter on.
- Pass a restore drill with compressed tables before dropping anything.

### 5.4 Replace the other JSON tables
`stage.fec_row` (76 GB) and `stage.cbp_row` (34 GB; needs a year column), then retire `fact.acs_bulk_estimate` (105 GB) once
`fact.acs_table_row` is proved equal.

### 5.5 Finish what the loads feed
Compare 2021 and 2007-2010 awards with published totals and add them to `checks.yaml`. Rebuild `mart_federal_awards_by_district`,
`mart_organization_overview`, `mart_federal_contract_awards`, the lobbying marts and the bill clause marts. Rerun `link-bill-laws` and
`mart_member_legislative_profile` after the bill retry. Schedule `check-data` and `check-columns` in the daily monitor.

### 5.6 Audit every dataset
For each source in `inventory/sources.yaml`: repeated files, missing years, missing fields, types, row count against files, one total against the publisher.
Fix, add checks, and write `docs/datasets/<source>.md`: what it is, years, grain, keys, joins, known problems, example query, link to
the publisher's documentation. 36 field lists exist; none of these guides do.

### 5.7 Move loaders to `files.py`
About 25 modules handle ZIP on their own, 17 CSV, 22 XML. Add XML, Excel and PDF readers when the first loader needs them. One loader per PR.

### 5.8 Reports and new data
- Company report joining contracts, lobbying, PACs and trades: **measure match accuracy first**.
- Senate stock trades; text recognition for the 29 percent of House trade reports that are scans (small trial first); court opinion text;
  more state and local data; population estimates 2000-2019.

### 5.9 Prove a stranger can do it
Full `research-db build` on a clean copy and empty database, including state legislature data, which still needs a manual restore. Put the Drive
backup script into the repo as a command. Index pass after a full cycle of loads. Split `cli.py` and `plans.py`.

## 6. Small things to tell the operator when relevant
17 leftover test containers and the changed `infra/scripts/pg_backup_mirror.sh` (uncommitted) are theirs to decide. The FEC and OpenStates MCP
tools failed to connect: restart Claude Code. `DATA_LOCATIONS.md` in the baseball project mentions a deleted copy.
