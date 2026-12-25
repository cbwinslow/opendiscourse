# Takeover plan: start here

Updated 2026-12-24 (about 06:00 UTC) for a Claude session starting with an empty context. It holds the operator's goals and decisions, the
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
`docs/PROJECT-STATE.md` before the drop. The nightly backup leaves out the rows of the replacement tables, so the test restore does
not cover them: also require that every original file they were loaded from is present with its registered checksum (`meta/pums-files-proof.log` for the survey records).
The drop of `stage.acs_pums_record` also waits until `meta/raw-to-drive.log` ends in COMPLETE, because part of `census/acs_housing_archive` has no copy off this server yet. If any check fails or cannot be run, keep the table and tell the operator.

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
- Live database: `postgresql:///opendiscourse?port=5434` (PostgreSQL 17, Alembic head `a4e9c7b2d156`). Use `timeout` and `</dev/null`.

## 0. Pick up here (2026-12-24, 06:00 UTC)

1. **Survey records 1996-2024 and the American Housing Survey are loaded**; every value matches its file.
2. **Old table proof** (`meta/pums/proof/results*.txt`): 2009-2019 and 2021-2023 are `PROVEN`; `od-prove-last` is running 2006, 2005 and 2024 (restarted). Whether the old table
   holds any other year is answered by step 3.
3. **`od-census-finish`** (`meta/census-finish-queue.sh`) waits for that and the nightly backup, then one at a time: lists every file and row count of the old table
   (`proof/old-table-files.txt`), runs the slow survey checks, and runs the restore drill. It drops nothing.
4. Compare `old-table-files.txt` with the `PROVEN` lines: every file must be covered, because the proof picks files by address and year. Then record the
   three results in `docs/PROJECT-STATE.md` and drop `stage.acs_pums_record` (approved, section 2), with a `lock_timeout`.
5. **TimescaleDB 2.32.3 is installed** (2026-12-24, 07:07 UTC). The first run of `load-area-tables` creates the extension in `opendiscourse`.
6. **Area tables, release 2022:** unit `od-area-tables-2022` (`meta/area-tables.sh 2022`); a rerun continues with the next 10 tables. Afterwards run
   `research-db check-data` for `area-tables-complete`, `area-tables-add-up` and `area-values-match-list`, and report size and speed to the operator **before** loading 2021, 2023, 2024.

**Watch:** `od-census-refused` still retries poverty and income 1997, 2006 and 2008 and one-year area tables 2005 and 2006; Census's website keeps refusing.
**The server hung on 2026-12-24 at 06:22 and its watchdog reset it.** Load rose from about 15 to over 70 while the nightly backup, the refresh, bill loads, a four-reader proof
and other checks ran together. PostgreSQL recovered; that night's backup did not finish (the one of 2026-12-23 is kept). Start big reads one at a time, and source
`meta/quiet.sh` and call `wait_calm` first. Jobs started with `systemd-run` do not come back after a restart: rerun the scripts named below.

## 4. State on 2026-12-23

### Code
- `main` holds everything through #278, including all of Gemini's work: #277 (bill citations as a table, faster explorer), #279 (state
  legislator, governor and state bill pages) and #280 (individual donations, Parquet).
- #281, #282, #284, #285 (typed survey tables) and #286 are merged. Units `od-merge-283`, `od-merge-284` and `od-merge-queue` show as failed:
  #284 did merge and only its last step failed; the other two were not looked into.
- **Folders:** work in `~/workspace/opendiscourse` or a worktree, merge by PR, and leave the main folder on `main`, because the scheduled jobs run from it.
  No extra worktree is left; all jobs run from the main folder. Logs of the removed ones are in `meta/worktree-logs`.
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
| `od-prove-last` | Old survey table proof, 2006, 2005, 2024 (`meta/prove-last.sh`) | main checkout |
| `od-census-finish` | Then file list, slow checks, restore test (`meta/census-finish-queue.sh`) | main checkout |
| `od-billtext-backfill` | Refresh, bill text 1999-1993, bills 105th-93rd, failed parts (`meta/bills-resume.sh`) | main checkout |
| `od-area-tables-2022` | All of the 2022 area release (`meta/area-tables.sh 2022`) | main checkout |
| timers | Congress refresh 05:15 UTC, monitor 06:30 UTC | main checkout |

A new migration on the live database must also reach any other checkout that runs loads, or its loads refuse to start.

### Data
- Loaded: awards 2007-2026, all years (2012-2025 compared and within 1 percent; 2021 assistance and 2007-2011 not yet compared); votes 1989/1990 to
  now; House trades 2014-2026 (58,320 trades); survey tables 2009-2024; jobs by district 2002-2024; court case index 2000-2026.
- Data checks: 12 in `inventory/checks.yaml`. Only open warning: 64 trade dates that members wrote wrongly on their own forms.
- Space (2026-12-24): 674 GB free on the data disk (floor 300), 110 GB on the system disk. Database 831 GB.
- Bill text: the load gave up on one year of the 108th Congress because `BILLS-108hr10v1rh` lacks bill details in the publisher's record; find that year and finish it.
- Lobbying is loaded back to 1999, but its own count falls 18,012 filings short of the publisher's for 1999-2006 and 2008: pages overlap on days with equal posting times.
  `load-senate-lda --year N --full-year` now repairs this; run it for those years.

### Findings not yet fixed
1. `stage.acs_pums_record` (286 GB) holds every 1-year survey record **twice** (national file plus state files). No report uses it.
2. FEC individual donations (`ingestion/fec_indiv.py`, 40,197,218 rows for 2026): unreadable dates and amounts become blank without keeping the
   printed text, amounts are floating point, bad bytes are replaced, extra fields are cut off. Only 2026 is loaded, outside PostgreSQL.
3. Live award marts still hold an old 200-award sample.
4. `pillow` 13.0.0 (through `pdfplumber`) has one open security alert, about `ImageMath`, which neither our code nor `pdfplumber` was seen to call; no fixed
   version exists yet. `orjson` is gone: `dlt` and `prefect` brought it in, no code used them, and both were removed on 2026-12-24.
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
- **Built:** the American Housing Survey 1973-2023 (PR #288, ADR 0009) and the 1996-1998 test counties. Still to do: the area tables, starting with 2022.
- The 5-year files (about 770 GB as CSV) are downloaded and not loaded. They repeat the 1-year records, except
  that Puerto Rico's 2020 records exist only there; the survey loader takes those. Ask before loading more.
- Then drop the old table once the three checks in section 2 pass. It should go from 286 GB to an estimated 18 GB compressed, plus the added years.

- **Area tables wait for compression (5.3).** Measured 2026-12-23: the 2022 release needs 225 GB in today's `fact.acs_table_row`, 101 GB in the leanest plain layout and
  28 GB compressed; see "Measured" in the design. Without compression sixteen years do not fit.

### 5.2 FEC individual donations in PostgreSQL
- **Built (ADR 0011, migration `c6d8f1a3e540`):** `load-fec-indiv --cycle N` fetches the FEC's current file, loads it in blocks of a million rows, proves each block and swaps
  the cycle in at once. Read `fact.fec_individual_contribution`; guide `docs/datasets/fec.individual_contributions.md`.
- **Next, after the operator has seen size and time:** load all 24 cycles (about 300 million rows, 21 GB of archives, about 19 GB of rows), never beside the area load.
- **Then:** replace `web/cold_fec.py` with a query of the view, rename "cold tier" on screen, and remove `ingestion/fec_indiv.py`. Keep `mart_member_fec_committees`, the
  API route, the MCP tool and the legal notice. The page leaves memo rows out of its sums, but the FEC says to include them in analysis of this file: show both.
- Ask before deleting `raw/cold/fec_indiv` (1.3 GB); its source ZIP stays. `stage.fec_row` also holds older copies of these rows (5.4).

### 5.3 Turn on compression
- **Done 2026-12-24:** TimescaleDB 2.32.3 installed and preloaded on `postgresql@17-main`, telemetry off. Restarts still need a yes: this cluster also serves `openstates`,
  `tarkka` and `streamfusion`.
- **Done:** `repositories/compression.py` compresses a table where the extension exists and leaves it ordinary otherwise; CI tests both. A new compressed table needs only a `Layout`.
- **Tested 2026-12-24 in a container:** TimescaleDB refuses to convert a table already split by year ("already partitioned"), and also one of its yearly parts. So
  `fact.acs_pums_*`, `fact.acs_table_row` and `fact.federal_award_year` each need a new table, a copy, a comparison and a rename, not a switch.
- **Done:** `restore_drill.sh` and the nightly backup handle compressed tables. The backup leaves out the rows of **every** compressed table, so compress only rebuildable ones.
- Measured on samples, bytes per row: survey 2,327 to 247; FEC 624 to 50; business 604 to 22; awards 748 to 132; no value changed. A unique key
  must include the partition column. Order rows for compression by the columns people filter on.
- Pass a restore drill with compressed tables before dropping anything.

### 5.4 Replace the other JSON tables
`stage.fec_row` (76 GB) and `stage.cbp_row` (34 GB; needs a year column), then retire `fact.acs_bulk_estimate` (105 GB) once
`fact.acs_area_value` (ADR 0010) holds 2021-2024 and every old value is found in it. `fact.acs_table_row` holds only chosen tables, so it cannot be the proof. It also stores markers such as
`-666666666` as NULL where `fact.acs_area_value` keeps them as published: count those as equal, and report them.

### 5.5 Finish what the loads feed
Compare 2021 and 2007-2010 awards with published totals and add them to `checks.yaml`. Rebuild `mart_federal_awards_by_district`,
`mart_organization_overview`, `mart_federal_contract_awards`, the lobbying marts and the bill clause marts. Rerun `link-bill-laws` and
`mart_member_legislative_profile` after the bill retry. Schedule `check-data` and `check-columns` in the daily monitor.

### 5.6 Audit every dataset
For each source in `inventory/sources.yaml`: repeated files, missing years, missing fields, types, row count against files, one total against the publisher.
Fix, add checks, and write `docs/datasets/<source>.md`: what it is, years, grain, keys, joins, known problems, example query, link to
the publisher's documentation. 36 field lists exist; none of these guides do.

### 5.7 Move loaders to `files.py`
Six more loaders moved on 2026-12-24. Those left write archives or read thousands of small XML files from one open archive; move them only if `files.py` gains a reader that keeps the archive open. 17 modules handle CSV on their own, 22 XML. Add XML, Excel and PDF readers when the first loader needs them. One loader per PR.

### 5.8 Reports and new data
- **Built 2026-12-24:** `load-statistics` for poverty, health insurance, permits, house prices and regional accounts. Government finances and
  population by age followed the same day. The voting survey 2010-2024 too. Next: the historical finance archive (1967-2012), whose files are kept but not loaded. A new product needs one reader in `ingestion/national_statistics.py` and its table.
- Company report joining contracts, lobbying, PACs and trades: **measure match accuracy first**.
- Senate stock trades; text recognition for the 29 percent of House trade reports that are scans (small trial first); court opinion text;
  more state and local data; population estimates 2000-2019.

### 5.9 Prove a stranger can do it
Full `research-db build` on a clean copy and empty database, including state legislature data, which still needs a manual restore. Put the Drive
backup script into the repo as a command. Index pass after a full cycle of loads. Split `cli.py` and `plans.py`.

## 6. Small things to tell the operator when relevant
17 leftover test containers and the changed `infra/scripts/pg_backup_mirror.sh` (uncommitted) are theirs to decide. The FEC and OpenStates MCP
tools failed to connect: restart Claude Code. `DATA_LOCATIONS.md` in the baseball project mentions a deleted copy.
