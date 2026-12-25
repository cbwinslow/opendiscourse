# North star: how the pipelines and the database should work

Date: 2026-12-25, from the operator's instructions of that day. This page says where the project is going and how far it is. Rules are in [AGENTS.md](../AGENTS.md), the ordered work in
[TAKEOVER-PLAN.md](TAKEOVER-PLAN.md), decisions made on the way in [NIGHT-WORK.md](NIGHT-WORK.md).

## The goal

Someone clones the project, runs one command, and gets as much official U.S. policy data as their disk allows: downloaded, checked, linked and kept up to date without further work. They ask questions of
people, bills, places, organisations and money, not of files.

## What the user should have to do

1. Install, then `research-db build`. It shows what will load, how large it is and which free keys are missing, and asks once.
2. Nothing else. Refreshing, resuming after a crash, waiting for a busy disk, retrying a refused download, checking and cleaning up are the project's work.

**Every change is judged by this:** does it add a step, a setting or a decision for the user? If so, automate it, give it a safe default, or say in the pull request why it cannot be avoided.

## How data flows

| Stage | Where | Rule |
|---|---|---|
| 1. Fetch | `DATA_ROOT`, listed in `ingest.artifact` | From the publisher only, with a checksum. Each file is kept once, compressed where the publisher offers it |
| 2. Load | `fact` and `core`, typed | Straight from the kept file into real types. No table of raw text or JSON in between for tabular files |
| 3. Prove | the load itself, then `inventory/checks.yaml` | Every value compared with the file; totals compared with the publisher's own |
| 4. Link | `core` identifiers | By official codes: BioGuide, FIPS, bill numbers, FEC and award ids. Never by name |
| 5. Answer | views and `mart` | Built from `core` and `fact`, rebuilt by command, never the only place a figure lives |
| 6. Keep fresh | timers, `research-db runs` | Each source says how often it changes; failures raise an alert |

## How the database is laid out

- **One table per kind of record, not per state or file.** Yearly parts only where a table is very large.
- **Smallest true type:** numbers as numbers, dates as dates, codes as text because of leading zeros. Long repeated names live once in a small table and are joined by a short key.
- **Large yearly tables are compressed** by TimescaleDB where it is installed, and are ordinary tables where it is not.
- **An index has to earn its place;** each one slows loading and takes disk.
- **What can be rebuilt from kept files is not in the backup.** What cannot be rebuilt is, with a copy off the machine.

Data types are set in the table definitions (`models/` and migrations), not in a later layer. Views and marts recode and total; they never repair types.

## Before changing something

Follow the change both ways and put the answer in the pull request:

- **Upstream:** publisher file, `inventory/census_files.yaml` or connector, reader, field list.
- **Downstream:** views and dbt models, checks, explorer pages, backup list, `inventory/build.yaml`, dataset guide, charter.
- **Beside it:** queued jobs, other sessions' branches, the disk while old and new exist together.

## How far we are

Measured 2026-12-25 on the live database (895 GB).

| Aim | State |
|---|---|
| One command builds everything | Exists. The core part was rebuilt from nothing; the larger profiles were not |
| No raw text or JSON tables | Ten `stage` tables still take 414 GB. The largest, `stage.acs_pums_record` (286 GB), has a proven replacement; `stage.cbp_row` (34 GB) is used by its loader only; `stage.fec_row` (76 GB) still feeds three reports |
| Compression | Three tables: 241 GB became 41 GB |
| Each file kept once | About 119 GB of loose Census tables repeat files inside kept ZIPs, by name and size; the byte comparison is queued |
| Links | People, bills, votes and places are linked. The new area tables are not yet used by reports, and Connecticut's new county codes of 2022 lack a match in `core.geography` |
| Loads never overload the machine | Jobs take turns, two at a time (`meta/quiet.sh`, this server only). To do: the same in the project itself, so that every user has it |

## Next, in this order

1. Restore test, then remove what is proven to be a copy.
2. Load the remaining censuses and area years; prove them; retire the old tables.
3. Move the turn-taking and the free-space guard into `research-db`, so that `build` can be left alone on any machine.
4. Point the reports at the new area tables (`fact.acs_area_value`) and close the gaps in `core.geography`. Measured on the 2022 release: missing are Connecticut's 884 tracts, 2,717 block groups
   and 174 county subdivisions under its nine new regions, plus 44 county subdivisions and 296 places elsewhere (278 of them in Indiana). The cause is wider than Connecticut: the list was filled from
   older releases and nothing adds the areas of a newer one. So the area loader should add every area it loads, for every release. Old and new Connecticut tracts then need a dated link: all 889 tract codes
   appear on both sides, only the water codes 990000 and 990100 repeat. An equal code is not yet proof of an equal area: check it against the Census Bureau's own relationship file first.
   Run all 49 checks; 20 have a result on the live database so far.
5. Replace `stage.fec_row` with typed tables, then the same for the other JSON tables.
6. Rebuild everything from nothing on a clean machine.
