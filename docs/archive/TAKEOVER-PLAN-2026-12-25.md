# Takeover plan: start here

Updated 2026-12-25 (15:00 UTC) for a Claude session starting with an empty context. It holds the operator's goals and decisions, the
exact state, and the ordered work. Read this file and `AGENTS.md`; that is enough to start. **Do not read `docs/PROJECT-STATE.md` whole
(very large)**: read the newest notes in `docs/log/`, and search the old file. Keep section 4 and 5 current as work finishes; delete what is done.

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
- **Repeated work becomes a tool or a skill (objective, 2027-01-01).** The rule is in AGENTS.md; the next candidates are on Linear CLO-368 and its follow-ups.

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
Both are done: the survey records on 2026-12-26, `fact.acs_bulk_estimate` on 2026-12-30 (results in `docs/PROJECT-STATE.md`).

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
- Conflicts in `docs/PROJECT-STATE.md` (branches from before `docs/log/`): keep both entries, and check that no `<<<<<<<`, `|||||||` or `>>>>>>>` line remains.
- Commands over two minutes go in the background; long loads run as `systemd-run --user --unit=od-...`.
- Live database: `postgresql:///opendiscourse?port=5434` (PostgreSQL 17, Alembic head `b7c4e9d2a618` on 2026-12-25; `research-db init-db` brings it up to date). Use `timeout` and `</dev/null`.

## 0. Pick up here (2026-12-25, 15:00 UTC)

`docs/NIGHT-WORK.md` holds the task list, the decisions and the questions to the operator. This section holds what runs and in which order it lands.

**The waiting lists.** Loads run from `meta/run-queue.sh LANE`, one unit per lane: `od-queue@disk`, `@web`, `@congress` and `@bls`. They come back by themselves after a restart of the server.
The steps are in `meta/queue/LANE.list` (`name|GB that must be free|command`), what happened is in `meta/queue/LANE.log`, and each step writes `meta/NAME.log`. To repeat a failed step, delete its
`.failed` and `.tries` files in `meta/queue` and start the unit. Add a load to a list; do not start it beside them.

**Next steps, in order (updated 2026-12-28, 01:25 UTC)**
1. **DONE 2026-12-26 — `stage.acs_pums_record` (286 GB) dropped.** All three proofs passed (`meta/pums-files-proof.log`: 90/90 files OK; `meta/restore-drill.log`: `2026-12-26T10:34:37Z DRILL PASSED`; `meta/raw-to-drive.log`: `2026-12-25T21:12:01Z COMPLETE`). Database size is **719 GB** (after `epa.sdwa` 22.8M-row load); `/mnt/storage` has **311 GB free (79% used)** and `/home/cbwinslow/workspace` has **893 GB free (68% used)**. `stage` still holds 129 GB (`fec_row` 76 GB, `cbp_row` 34 GB, `tiger_feature` 13 GB, `acs_bulk_row` 5.5 GB) — do not drop until proven promoted.
2. **DONE 2026-12-26 — Political core additions merged & live.**
   - `govtrack/misconduct` (#337, migration `c7e4b2d9a513`): 515 cases, 1,266 consequences, 515/515 linked to `core.person` by GovTrack ID; both data checks passed.
   - `disclosures.senate_trades` (#338, migration `d4b8e2f6a913`): pure-HTTP connector adapted from MIT `DMulajkar/Quantgress`. Backfill **COMPLETE** for all years 2012-2026: **2,447 reports, 16,912 trades**; `senate-trades-match-count` passed.
3. **Outcome dataset wave (2026-12-26/28, from `inventory/dataset-roadmap.yaml`):**
   - **DONE — `cdc.places`** (#340, migration `e5c9a3b7d142`): **6,598,583 rows** loaded across county (229,298), place (2,150,438), tract (3,047,284), and ZCTA (1,171,563). `cdc-places-complete` passed.
   - **DONE — `epa.echo`** (#341, migration `f6a1c8d3e924`): **3,249,932 facilities** loaded from `echo_exporter.zip` (133 columns, all rows kept via `source_row_number` PK + `raw_record` JSONB). `epa-echo-complete` passed.
   - **DONE — `fbi.crime`** (#342, migration `a7c2e9f4b183`): **19,645 agencies, 250,920 monthly crime rows** (all 50 states + DC, 10 offenses, 1985-2025). `fbi-crime-complete` passed.
   - **DONE — `epa.cases`** (#344/#348, migration `b8d3f1a6c294`): **672,460 rows** loaded (137,469 enforcements, 206,078 facilities, 125,901 penalties, 203,012 defendants). `epa-cases-complete` passed.
   - **DONE — `cdc.mortality`** (#345, migration `c9e4a2b7d153`): **565,129 rows** loaded (leading causes, weekly deaths, tract life expectancy). `cdc-mortality-complete` passed.
   - **DONE — `epa.sdwa`** (#347/#350/#351/#352, migration `d1a5e8c3f204`): **22,834,127 rows** across all 11 tables (434,757 water systems, 939,373 LCR samples, 2.53M site visits, 15.55M violations/enforcement). `epa-sdwa-complete` passed (2026-12-28).
   - **SCAFFOLDED — `epa.tri`** (Basic Plus, worktree `od-wt-epa-tri`, Linear `CLO-295`).
   - **BLOCKED / NEEDS REVIEW:** `hud.chas` (`huduser.gov` is behind an AWS WAF challenge — do not bypass; check HUD Open Data ArcGIS Hub later).
4. **Census status & fixes (2026-12-27/28):**
   - **DONE:** `census-2020`, `census-118`, `census-119`, `area-2024`. **RUNNING:** `area-2023` in `od-queue@disk` (started 2026-12-27 17:34Z; `area-2021` and `donations` queued next).
   - **`census-2000`:** loaded 2026-12-31, all 286 tables, after the operator accepted four median ages that differ between the nation's file and a state's.
   - **`census-2010`:** fixed in #348 and #399 (levels `463` and `465`). Loaded 2026-12-30: all 333 tables of Summary File 1, and every level adds up.
   - **`census-voting` (`decennial_pl 2020`):** Census refuses the folder page of Iowa at any pace but gives the file in it; the 53 files are named in `inventory/census_files.yaml` (#393). Loaded 2026-12-30.
5. **Validation audit (`ingest.data_check`, 2026-12-28):** **62 passed**, **8 failed** (`area-tables-complete`, `area-tables-add-up`, `donations-complete`, `executive-business-complete`, `nominations-complete`, `statistics-years-complete` 1997/2006/2008, `trades-after-filing`, `unemployment-adds-up`), **0 `could_not_run`** (`federal-reserve-complete` fixed in #353; `kept-files` fixed in #354), **2 not yet loaded** (`amendment-votes-exist`, `census-voting-districts-add-up`).
6. **Tooling & tracking (2026-12-28):** `scripts/status.sh` and `scripts/new_connector.py` merged (#352); `AGENTS.md` updated with free/OSS, proactivity, and Linear rules; Linear project `opendiscourse.com` (`P-CLO-1`) active (CLO-291 Done, CLO-292..295 open).
7. **State legislature data (`CLO-294`):** `data-2026-12` restored cleanly (`1,578,590` bills vs `1,563,934` active; `1,214,981` votes vs `1,194,492` active). Next: compare, `activate-openstates`, `promote-openstates --all-states`, rebuild marts with `+`, then confirm with operator before dropping `openstates_stage_202607` (38 GB).
8. **Then:** Finish `epa.tri`, then remaining outcome sources (`nces.ccd`, `ed.crdc`, `cfpb.hmda`, `fcc.bdc`), Congressional Record floor debates (`backfill-govinfo-record`), committee hearings (`load-govinfo-hearings`), federal courts (`load-court-cases` / CourtListener bulk), and RAG/citation search over `core.document_chunk`.

**The server has stopped by itself twice** (2026-12-24 06:22, 2026-12-25 09:20 UTC); its watchdog restarted it. The cause is not known; the first time memory was short. Start big reads one at a time, and in a
script source `meta/quiet.sh` and call `wait_calm` first.

## 4. State on 2026-12-25

### Code
- `main` holds everything through #325. Open and ours: 321, 322 and 323 (drafts, see section 0). Not ours: #299, #129 and #107.
- Work in a worktree and leave `~/workspace/opendiscourse` on `main`: the scheduled jobs and the lanes run from it. `~/workspace/od-wt-trial` and `od-wt-trial5` belong to the two trials.
- Merge with `meta/ship-pr.sh NUMBER COMMIT` as a user service: it waits for the checks, merges, and brings the main folder and the live schema up to date.
- A macOS check that "fails" with zero steps means GitHub had no free machine: rerun it.
- Timers: Congress refresh, state legislature refresh, command monitor, data checks (`systemctl --user list-timers 'od-*'`). Dagster runs and only watches.
- A new migration on the live database must also reach any other checkout that runs loads, or its loads refuse to start.

### Data
- **Census:** survey records 1996-2024; the American Housing Survey; area tables of five-year 2022 and one-year 2021-2024. Queued: one-year 2009-2019, the census of 2000, the detailed DHC-A and DHC-B and the island areas of 2020, five-year 2021, 2023 and 2024.
  What is missing and why: `docs/research/2026-12-25-census-completeness.md`.
- **National series from their publishers:** national accounts (17,364 series) and the Federal Reserve. Do not load them from FRED; its terms are in the plan of 2026-12-25.
- **Congress:** votes from 1989/1990, nominations from 2017 (older ones are loading), older bills and bill text are loading. House trades 2014-2026.
- **Money:** awards 2007-2026; donations of 1980 and 2016-2026; lobbying from 1999.
- Database 901 GB; about 550 GB free on the data disk, of which 300 stay free.

### Findings not yet fixed
1. `stage.acs_pums_record` (286 GB) holds every one-year survey record **twice** (national file plus state files). No report uses it; it goes under section 0.
2. The older donation files (`ingestion/fec_indiv.py`, Parquet) are replaced by `load-fec-indiv`; the screen still reads them until `feat/donors-postgres` is merged.
3. Live award marts still hold an old 200-award sample.
4. `pillow` 13.0.0 (through `pdfplumber`) has one open security alert, about `ImageMath`, which neither our code nor `pdfplumber` was seen to call; no fixed
   version exists yet. `orjson` is gone: `dlt` and `prefect` brought it in, no code used them, and both were removed on 2026-12-24.
5. Large indexes with no recorded use (`business_pattern_lookup_idx` 4 GB): the counters restarted on 2026-12-25; look again from 2027-01-01 before removing any.

## 5. Work, in order

### 5.1 Census
- Design: `docs/superpowers/specs/2026-12-23-census-overhaul-design.md`. The whole country and every record, never a part or a sample.
- Survey records: loaded and proven; guide `docs/datasets/census.acs_housing_archive.md`. The five-year survey files (about 770 GB as CSV) are kept and not loaded: they repeat the one-year records, except Puerto Rico's
  2020 records, which the loader takes from them. Ask before loading more.
- Area tables (ADR 0010) and the older formats: section 0, steps 2 and 5. Loaded in full: Summary File 1 of 2000 and 2010, and of 2020 the Demographic and Housing Characteristics, the redistricting file, the detailed groups (DHC-A and DHC-B) and the files for the 118th and 119th Congress. Not loaded: the island areas of 2020, Summary Files 2 to 4 and the other products in `docs/research/2026-12-25-census-completeness.md`.

### 5.2 FEC individual donations in PostgreSQL
- `load-fec-indiv --cycle N` (ADR 0011); guide `docs/datasets/fec.individual_contributions.md`. The operator approved all cycles; those of 1982-2014 are the last step of the `disk` lane.
- **Then:** `feat/donors-postgres` replaces the Parquet reader behind the donor screen. The page leaves memo rows out of its sums, but the FEC says to include them in analysis of this file: show both.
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
- **Done 2026-12-26:** a restore drill with compressed tables passed (`meta/restore-drill.log`; the 2022 area tables had been compressed since 2026-12-24).

### 5.4 Replace the other JSON tables
`stage.fec_row` (76 GB) and `stage.cbp_row` (34 GB; needs a year column). `fact.acs_bulk_estimate` (105 GB) is retired: `fact.acs_area_value`
(ADR 0010) holds each of its values (2026-12-30). `fact.acs_table_row` holds only chosen tables, so it cannot be the proof. It also stores markers such as
`-666666666` as NULL where `fact.acs_area_value` keeps them as published: count those as equal, and report them.

### 5.5 Finish what the loads feed
Award totals of 2008-2011 and 2021 are checked; USAspending's search has none for 2007. Rebuild `mart_federal_awards_by_district`,
`mart_organization_overview`, `mart_federal_contract_awards`, the lobbying marts and the bill clause marts. Rerun `link-bill-laws` and
`mart_member_legislative_profile` after the bill retry. `check-data` runs every day.

### 5.6 Audit every dataset
For each source in `inventory/sources.yaml`: repeated files, missing years, missing fields, types, row count against files, one total against the publisher.
Fix, add checks, and write `docs/datasets/<source>.md`: what it is, years, grain, keys, joins, known problems, example query, link to
the publisher's documentation. On 2026-12-25 there are 56 field lists and 20 guides.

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
The FEC and OpenStates MCP
tools failed to connect: restart Claude Code. `DATA_LOCATIONS.md` in the baseball project mentions a deleted copy.
