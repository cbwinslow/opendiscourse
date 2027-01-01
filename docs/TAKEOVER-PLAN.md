# Takeover plan: start here

Updated 2027-01-01. It holds the operator's goals and decisions, the state, and the ordered work. Read this file and `AGENTS.md`; that is
enough to start. Delete a line when its work is done; the story of it goes in `docs/log/`. The longer plan of 2026-12-25, with older
findings and details, is `docs/archive/TAKEOVER-PLAN-2026-12-25.md`: search it, do not read it whole.

## 0. How we work (operator, 2027-01-01)

- **One building session at a time.** Sessions side by side waited on each other and spent the week's limit on messages. Start a fresh session
  for a new task; this file and Linear carry the state, not the chat.
- Loads run in the waiting lists without any session: `od-queue@disk`, `@web`, `@congress`, `@bls`. Steps are in `meta/queue/LANE.list`, what
  happened in `meta/queue/LANE.log`, each step's output in `meta/NAME.log`. To repeat a failed step, delete its `.failed` and `.tries` files and start the unit.
- No session watches a load. Look when you need the result; `check-data` runs every day and reports failures.
- Remove a worktree when its pull request is merged, after looking for unsaved files.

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

Deleting `stage.acs_pums_record` and `fact.acs_bulk_estimate` was approved on 2026-12-23 and is done.

**Still needs a yes from the operator, each time:** restarting PostgreSQL; deleting the JSON stage tables or the Parquet folder; deleting
their files; spending money; new accounts or keys; non-government or licensed sources; moving Docker (about 80 GB, needs downtime).

## 3. Rules that are easy to miss

- Never print secrets; name keys only. Never send personal details to outside services.
- Do not restart the server or PostgreSQL while loads run.
- Blocked unless the operator asks for that exact action: `createdb`/`dropdb` on anything but `mlb_test`, and destructive `psql` against `mlb`.
- Never name-match people. Measure how often a new join rule is wrong before using it.
- Rebuild a mart with `research-db build-marts --select <name>`; never replace a table without its dependants.
- Leave `~/workspace/opendiscourse` on `main`: the scheduled jobs and the lanes run from it. Ship with the `opendiscourse-ship` skill.
- Long loads run as `systemd-run --user --unit=od-...`. Before big reads, source `meta/quiet.sh` and call `wait_calm`: the server has stopped by itself twice, cause unknown.
- Do not hold a long read open beside a schema upgrade: one delayed the upgrade of #482.
- The nightly backup leaves out the rows of every compressed table, so compress only what can be loaded again.
- Live database: `postgresql:///opendiscourse?port=5434` (PostgreSQL 17). Use `timeout` and `</dev/null`.

## 4. Work, in order

1. **Double politicians** (CLO-368): the 52 confirmed people are joined (`docs/log/2027-01-01-one-session-and-join.md`). Left: a new promotion of the OpenStates
   votes may load votes that were skipped because two people held one number (53 open `multiple_owners` conflicts); measure that first.
2. **State bills** (#482, live; CLO-329, GitHub issue 444). `meta/openstates-bill-records.sh` waits in the `congress` lane. Removing `meta/queue/HOLD-openstates`
   starts it by itself: about 3 hours, then two checks. Then a note in `docs/log/`.
3. **People and bodies of OpenStates**, branch `feat/openstates-register` (`od-wt-osregister`, rebased, only on this server). Left: database tests
   (`test_openstates_kept.py` needs `--timeout=2400`), push, pull request, `load-openstates-register`, its check.
4. **2020 census of the four island territories**, branch `feat/census-islands` (CLO-327), pushed. Left: rebase its last two commits after item 3, add the
   territories to the second list in the check `census-tables-complete`, pull request, load, checks.
5. **EPA toxic releases** (CLO-359): the `disk` lane is loading the last years. Then its four checks, a note, and the charter `epa.tri` to `active`.
6. **Doubled steps of state bills** (CLO-363): nothing counted or cleaned yet. `promote-openstates --older-copies-only` cleans; one counting query
   over `core.bill_action` is too slow and needs a straight read of the table. Best before the monthly refresh of January 5.
7. **Daily checks.** Failing: `laws-numbered-without-gap`, `laws-of-bills-have-text`, `trades-after-filing`, `unemployment-adds-up`,
   `us-code-titles-absent`, and two EPA checks until item 5 ends. Stopped by the time limit: `amendments-listed-are-held`,
   `govinfo-packages-complete`, `laws-one-bill-per-law`. Record what the publisher printed wrongly; fix the rest.
8. **Small leftovers.** `feat/study-join-views` (report tables and a measured map of joins; only on this server; maker unknown) needs a review.
   `docs/adr-0015-corrections` belongs to open pull request #333. The four unsaved files in `od-wt-census` are an older rule that #441 replaced: do not merge them.
9. **First research question** (CLO-366), chosen by the operator.
10. **New sources:** the federal budget (CLO-357), then FEMA disasters (CLO-345).

Later: replace `stage.fec_row` and `stage.cbp_row`, audit every dataset, bill texts of OpenStates (measure the overlap first), prove that a
stranger can build it, split `cli.py` and `plans.py`. Details are in the archived plan; check each against the live state first.

## 5. Waiting for the operator

- Merging #333 and #383.
- 2.2 TB of scanned hearings, 1957-1987: recommended as links only.
- `stage.acs_bulk_row` (5.6 GB): not proven to be a copy, so it stays.
- The 185 likely and 82 doubtful double politicians stay apart until somebody reads another source for them.
