<!-- bmad:context -->
<!-- Verified 2026-09-14 against 5fa7c49724f9d41cd1254b27d1744c6e4920d704. Managed by bmad-project-context; edits inside this block are replaced on refresh. Keep anything you want preserved outside the markers. -->

## OpenDiscourse

Provenance-first U.S. public-policy research warehouse. PostgreSQL 17/PostGIS,
database name `opendiscourse`. Software SDD is BMAD; data SDD is `inventory/`.
Start from `_bmad-output/specs/spec-opendiscourse/SPEC.md` and
`_bmad-output/planning-artifacts/epics.md`, not archived ChatGPT essays.

## Policy

- Hierarchy of truth, highest wins: current code+tests → migrations/schema →
  architecture spine/ADRs → active BMAD spec/story → GitHub → agent memory →
  old chats → model guesses.
- Search for a maintained project before writing acquisition, parse,
  orchestrate, search, or export code. Wrap it; own evidence and canonical
  keys. Catalog: `reuse.md` beside the spec.
- Every source is acquired from its original government endpoint over the network,
  into the user's `DATA_ROOT`, then inventoried (artifact registry), then ingested into
  the data model: download -> inventory -> ingest, runnable by anyone on their own machine.
  Respect each publisher's `robots.txt`, stated crawl delays, API limits, and firewalls
  (never bypass a WAF/CAPTCHA; see `docs/research/2026-12-29-provider-rate-limits-and-robots.md`).
  Never ship a loader, script or default that reads a machine-specific path (a legacy
  lake, a homelab folder, `/mnt/...`). Data already sitting on the operator's server is
  a shortcut for that machine only, not an input to the project.
- Adding a source is a Connector (`SPEC.md` CAP-2). Do not add `if/elif` to
  `cli.py`, `plans.py` HANDLERS, or `registry.sync`. Keep provider-specific
  behavior at the adapter boundary.
- Do not write OpenStates dump tables; read `openstates_source` FDW only.
  FDW is not the researcher contract; promote into `core`/`fact` (AD-8).
- Do not name-match people. Federal person *joins* need BioGuide (Epic 3).
  FEC/disclosure/elections politician joins stay gated by `person_join` in
  `inventory/sources.yaml`; call `identitygate.require_person_join` before promoting
  person-keyed rows. **Work order (operator, 2026-11-27):** (1) House vote to bill links,
  federal refresh and its automation; (2) federal voting profiles; (3) campaign finance;
  (4) disclosures and trades, small trial first; (5) bill explanations; state data after.
  This replaces the 2026-10-10 rule that money and disclosure work wait for Story 10.6;
  Epic 10 is paused, not dropped. Each source still first needs a written contract
  (coverage, licence, size) and a capacity preview. `inventory/dataset-roadmap.yaml`
  still marks rows `slice_proven`/`epic7`; change a row's gate only in the story that
  opens that source.
- No news product. Members' STOCK Act trades and other
  required disclosures are an allowed source domain. GDELT/news is allowed only as
  evidence that a statement was reported (link plus short quote, lower trust).
  Report cards are derived `mart` outputs over evidence-backed `core`/`fact` rows,
  built from versioned metrics that carry a reliability tier (established,
  estimated, exploratory). Never an opaque single score and never verdict labels
  such as "bribed", "insider trading" or "lie": show timelines and both items.
  Vision: `_bmad-output/planning-artifacts/briefs/brief-OpenDiscourse-2026-10-10/`.
- Never commit secrets or `.env`. Capacity gate fails closed on unknown size.
- `dlt` writes `stage` only, never `core`/`fact`.

## Operating mode (operator, 2026-12-19): coverage-first, plan then build

Supersedes the story-by-story habit. Plan: `docs/MASTER-PLAN.md`; decision: `docs/adr/0007-coverage-first-and-storage-tiers.md`.

- **Plan the whole target first.** Before code for a source, write its charter (`inventory/charters/_template.yaml`):
  every vintage/congress/cycle the publisher offers, grain, link keys, storage tier, ingest, refresh, licence, size,
  verification. Work in waves (Master Plan section 6), not single tables. Do not ship a thin slice and call the source done.
- **Maximum history.** Load all years, all congresses, all entities a source offers. Anything missing must be named in the
  charter as a publisher limit (or `unverified`). Facts always carry vintage/period; marts are parameterised views, never the store.
- **Standing download approval (replaces "ask before any multi-GB download").** No question needed for an official
  government publisher's bulk file or API when all hold: capacity preview recorded, size per source at most 100 GB,
  at least 300 GB free on the data volume after load, licence terms read and noted, resumable download, evidence retained.
  Ask the operator for: non-government or licensed sources (DIME, LegiScan, OpenSecrets, commercial), data-use agreements,
  paid tiers or new keys, anything over 100 GB per source, or anything that would breach the free-space floor.
  Name-matching, secrets, news product, opaque scores remain forbidden.
- **One database.** PostgreSQL holds everything (operator, 2026-12-23); no Parquet tier, ClickHouse or DuckDB store. DuckDB may be
  used inside a loader. Do not add new JSON-per-row stage tables for tabular files: use typed columns. Large yearly tables will use
  TimescaleDB compression as designed in `docs/superpowers/specs/2026-12-23-postgres-only-storage-design.md`.
  Never delete retained evidence to save space.
  This includes FEC individual donations: they load into a typed PostgreSQL table, not a Parquet folder.
- **Weigh decisions.** Any hard-to-undo design choice gets written options with pros, cons and downstream effects (ADR).
- **Everything flows through the command center** (Master Plan section 7): commands, spans, errors, durations, anomalies.
- **A stranger can rebuild it.** Each source ships its connector, charter, tests and a `bootstrap` profile entry with a size preview.
- **Use the tools.** Use the project skills and review skills (`code-review`, `pr-gatekeeper`, `silent-failure-hunter`) and search
  GitHub/publisher docs for maintained code before writing acquisition code; record the decision in `reuse.md`.

## Hard rule: full coverage, always (operator, 2026-12-23)

**Load the whole country and every record. Never a part of it, never a sample.** This overrides speed, size and convenience.

- Every source covers all states, DC, the territories the publisher includes, every area at every level it publishes, every person, home,
  business or filing in the file, every table, every column and every year. Census data means all of the nation's areas.
- The list is not exhaustive: it applies to whatever a source counts. Nothing is dropped without a stated reason.
- A sample or a small state is allowed only to test code. It is never loaded as the dataset, and never called done.
- Do not narrow a source to save time, space or tokens. If something cannot be loaded, stop and tell the operator what and why.
- Compare what we hold with the publisher's own list of files, areas and rows before calling a source complete, and add that comparison to
  `inventory/checks.yaml`. Counting only our own files hides what was never fetched: in 2026-12 half of the ACS tables were missing that way.
- Remove a repeated copy only after proving, record by record, that the kept copy holds everything. If two versions differ, keep the fuller
  one and load whatever only the other has.
- Load as published first. Recodes, totals, labels and joins are views or separate tables.

## What this project is for (operator, 2026-12-22)

A tool that a think tank or non-profit can clone and use to research politicians, businesses, bills, states and
districts at federal, state, local and country level. The code and the database are one product and must keep working
together: whatever is in the database can be downloaded, loaded, refreshed, checked and explained by code in this repo.

- **The user's effort is the scarcest resource.** One command should download, load, link, check and refresh. A change that adds a step, setting or decision for the user
  automates it, gives it a safe default, or says in the PR why it cannot. Direction and progress: `docs/north-star.md`.
- **Follow every change both ways** before finishing it: upstream (file list, reader, field list) and downstream (views, dbt, checks, explorer, backup list, build list, guide), plus running jobs.
- **Keep every published field that could be useful.** Give it a typed column, or keep it in the stored record and say so
  in `inventory/fields/<source>.yaml`. Leaving a field out needs a reason there.
- **Real types and real joins.** Dates, numbers and codes get their own type; keep the printed text only where it says more.
  Join on official identifiers. Before approving a new join rule, measure how often it picks the wrong record.
- **Schema changes go through Alembic**, and the code, dbt models, field list and `inventory/build.yaml` change in the same PR.
- **Open files through `files.py`** (ZIP, gzip, CSV, fixed-width). Before loading a set of files, check that none repeats another,
  such as a national file beside state files.
- **Reuse before writing.** Start a new source from `ingestion.connector.BaseConnector` (write only the stages you need).
- **Every source gets data checks.** Add at least one completeness check and, where the publisher states a total, one
  control-total check to `inventory/checks.yaml` (a query that returns the problems). `research-db check-data` runs them,
  stores results in `ingest.data_check` and raises failures in `runs anomalies` and the alert file. Rules decide pass or
  fail; an AI may suggest checks or explain a failure, never decide one.
- **Everything is tracked (telemetry & OpenTelemetry).** `ingest.command_run` records every command with its error and code version; `ingest.span`
  times each connector stage, download and database step. Every new provider must wrap its `httpx.Client` with `telemetry.instrument()`, and every new
  connector or loader must decorate slow/fragile functions with `@spans.traced(...)` or wrap stages in `with spans.span(...)`. When optional OpenTelemetry
  (`otel` extra) is installed and `OTEL_EXPORTER_OTLP_ENDPOINT` is configured, `spans.py` emits matching OTel spans automatically (ADR 0013 Stage 3).
- **Jobs are visible, honest and safe to restart** (operator, 2026-12-25; ADR 0013). Every job runs as a `research-db` command, so it is recorded. A failure says what
  happened, why, and what to do next, and is never swallowed; "loaded with gaps" is never reported as complete. A stopped job carries on when started again.
  Monitoring never breaks a load. New loads go in `inventory/build.yaml`, which Dagster reads (`docs/orchestration.md`), not in a shell script that waits on another.
- Extensions, packages and tools may be added when they earn their place; record the choice in `reuse.md`.

## Working beside other AI sessions

Claude, OpenCode and Gemini/Antigravity all work on this project (operator, 2027-01-02). Each tool runs one building session at a time; a new task gets a fresh session, and loads run without one. Every session:

- Reads the newest notes in `docs/log/` (`ls docs/log | tail`) and `gh pr list` before starting, and rebases on `origin/main` before a PR.
- Starts from its own queue, without waiting to be told: first answer review comments on its open pull requests, then take the top open issue under
  its own name on the coordination board (Linear CLO-319). Finish one, push, comment what was done and checked, then take the next. Claude keeps the board. An empty queue means stop, not invent work.
- Claims its task first: set the Linear issue to `In Progress` and name the tool and branch in a comment. Skip an issue that is `Done` or that another tool has claimed; if
  finished work looks wrong, comment with the evidence instead of redoing it. Claiming one issue does not claim its neighbours.
- Commits and pushes its branch at least at every stop, as a draft pull request if unfinished. Work that exists only as unsaved files can be lost and nobody can review it.
- Checks the files of open pull requests (`gh pr diff N --name-only`) before editing the same ones, and leaves another tool's branch and folder alone: comment on its pull request.
- Has its work checked by a different tool, or by the operator, before merging, with the claimed numbers and tests run again.
- Works in its own `git worktree` on its own branch. Never switch branches, stash or discard edits in a checkout you did not create.
- Adds one short note per change as a new file, `docs/log/YYYY-MM-DD-<subject>.md` (see `docs/log/README.md`), so parallel branches do not collide.
- Does not start a second copy of a running load, or restart PostgreSQL. Check `systemctl --user list-units 'od-*'`.
- Claude keeps the plan and the backlog in order; the other tools own the issues they claim. The plan and state are in `docs/TAKEOVER-PLAN.md`.

## Where things are

- Product contract: `_bmad-output/specs/spec-opendiscourse/SPEC.md`
- Architecture: `_bmad-output/planning-artifacts/architecture/architecture-opendiscourse-2026-09-14/ARCHITECTURE-SPINE.md`
- ADRs: `docs/adr/0001-postgres-system-of-record.md` (Postgres system of
  record); `docs/adr/0002-schema-invariants.md` (identity, provenance,
  ownership, schema ≠ ingest); `docs/adr/0006-district-period-and-packed-acs.md`
  (jurisdiction-time boundaries, crosswalks, packed ACS facts)
- Project skills (`.agents/skills/opendiscourse-*`, linked in `.claude/skills/`): `connector`, `schema-change`, `provenance`, `testing`, `rebuild`,
  `corrections` (wrong published data, one person with two records), `study` (a research question), `ship` (worktree to merged PR)
- Data registry: `inventory/sources.yaml`, `plans.yaml`, `contracts/`
- HTTP only: `src/opendiscourse_research/providers/`
- Pipelines: `src/opendiscourse_research/ingestion/`
- SQL only: `src/opendiscourse_research/repositories/`
- Runtime SQL: `sql/query/`; bootstrap schema: `sql/NNN_*.sql`; catalog from
  Alembic baseline `d207df35ca10` onward
- Upstream clones: `vendor/` (gitignored); refresh `uv run research-db bootstrap-upstream`
- Planning index: `_bmad-output/README.md`
- **Start with `docs/TAKEOVER-PLAN.md`: goals, decisions, state and ordered work.** `docs/log/` holds the dated notes, one file each; add one
  when a decision or status changes. `docs/PROJECT-STATE.md` is the log up to 2026-12-31 (large: search it, add nothing).
- District/GIS programme: `_bmad-output/specs/spec-district-linked-context/SPEC.md`, its `stories.yaml`, `inventory/geography-vintages.yaml`, and `inventory/dataset-roadmap.yaml`. Follow story dependencies; a roadmap row alone is not authorization.

## Running and verifying

- Use `uv run` / `just check-fast`. Bare `pytest` or `ruff` may miss the
  project environment.
- Fast lane (CI `fast` job): `just check-fast` or `bash scripts/ci/check_fast.sh`
  — `ruff check src` plus `pytest -m "not db and not slow and not live and not e2e" -n auto`.
- DB tests: `just check-db` (needs `OPENDISCOURSE_TEST_DATABASE_URL` or
  testcontainers). Do not pass `-n` for DB tests.
- Full suite: `just check-full`. Never run `-m live` in ordinary CI.
- App DSN default: `postgresql:///opendiscourse?port=5434`. Docker Compose
  fallback is port `5433`, still database `opendiscourse`.
- `ty`, `ruff format`, and `sqlfluff` are installed but not merge gates.

## Conventions that differ from defaults

- To find who uses a function, `codegraph callers <name>` or `codegraph impact <name>` prints less than a text search
  (index once per checkout with `codegraph init`). `codegraph explore` prints about 23 KB; read the file instead when you know it.
- Long work uses `opendiscourse_research.feedback` (spinner or progress bar,
  phase, resume, actionable failure) — not ad-hoc prints.
- Bound parameters only; JSON via `psycopg.types.json.Jsonb`.
- Alembic for catalog/core/fact/ingest/stage. Raw psycopg for COPY, set-based
  promotion, OpenStates FDW, and caller-supplied legislative transactions.
- Federal people join on BioGuide, never display name.
- Change class: XS/S → `bmad-build`; M → `bmad-spec` then Build; L/XL →
  existing PRD/spine/epics. Do not add OpenSpec or Spec Kit.
- TEA/pytest: warehouse tests, not Playwright-first.
- New public modules need docstrings. Tests ship with the change, including
  failure, idempotency, resume, and provenance cases when they apply.
- Small cohesive commits; agents may commit and push focused work. Imperative
  subject plus body when the why is not obvious.
- Gemini/Antigravity ("AGY") may take issues from its queue (operator, 2027-01-02), but never merges its own work: four unreviewed merges broke evidence
  and were reverted in #26. Claude or the operator reviews it first, running the tests and the claimed numbers again. Older AGY-authored code still in the
  tree (e.g. Story 1.6 tests) is unverified until that is done. Never trust "tests passed" on its own.
- Tools hand work over through Linear and GitHub, or through a provider's own command (`opencode run`, `opencode acp`, `agy --print`, `agy acp`). Never use one
  provider's login or token inside another tool, and never let an unattended tool approve everything against the live database.
- Merge your own PRs once CI is green (standing operator instruction, 2026-09-19);
  do not ask. Squash merge, subject ending `(#N)`. Reproduce CI failures locally
  (CI runs all DB tests against one shared database, so tests that write rows
  must clean them up) instead of dismissing them.
- Stacked PRs: merge the parent, then `git rebase --onto origin/main <old parent tip>
  <branch>`, force-push with lease, retarget via `gh api -X PATCH
  repos/cbwinslow/opendiscourse/pulls/N -f base=main` (`gh pr edit --base` fails on a
  deprecated GraphQL field), then close and reopen the PR: a base change does not
  trigger `fast`/`test`.

## Known pitfalls

- Rebuild one mart with `research-db build-marts --select <name>` or `dbt run --select <name>+` (note the `+`). Without the `+`,
  replacing a table silently drops the views built on it; four live views were lost that way (2026-12-22).
- `cli.py` and `plans.py` are god modules. New sources go through a Connector,
  not another dispatcher branch.
- `IngestionRun` is a provenance context manager, not a Connector.
- `core.embedding.vector_values` is `real[]` for portability; the live cluster
  has pgvector but promotion is a later ADR.
- `censusdis` is Hippocratic-licensed — do not add it as a required dependency.
- OpenStates database `openstates` is a provider snapshot; do not merge it
  into `opendiscourse`. Do not ingest Congress.gov/GovInfo/clerk rows into
  the dump; combine in `core` by identifier.
- Read artifacts only through `ingest.current_artifact` /
  `repositories/artifacts.py` (newest *usable* version). Never write
  `ORDER BY artifact_version DESC LIMIT 1` in a loader: a failed refresh appends
  a provisional version that would shadow verified bytes (Story 1.7).
- Retained artifact files are evidence: never overwrite or delete one to fix an
  error. Wiping and re-ingesting untrustworthy *derived rows* is authorized by the
  operator; do it when it is the right fix, and record what you wiped in
  `docs/log/` or the run ledger. No need to ask first.
- The 10-stage Connector is current (Story 2.3), not sacred; do not redesign
  it on the FRED branch. `docs/research/2026-09-15-chatgpt-architecture-rereview.md`
  and `docs/research/2026-09-17-chatgpt-schema-review.md` are research, not
  replacement epic lists. Keep-and-refine; AD-10 is the absorb.

<!-- /bmad:context -->

## Talking to the operator (mandatory, every reply)

The operator is not a database engineer and does not follow jargon. Every reply to them:

1. **Starts with the plain answer**: what happened or what you recommend, in ordinary words, before any detail.
2. **Explains terms the first time** (one short phrase: "a trigger is a rule the database runs by itself"). Prefer
   "the database refuses the edit" over "raises 42501". Say what a thing is *for* before what it is called.
3. **Gives options with a recommendation** whenever there is a choice: each option in one or two plain sentences,
   what it costs or risks, then "I recommend X because Y". Name your concerns and doubts, do not bury them.
4. **Ends with what happens next** and whether anything is needed from the operator.
5. **Never drops information to keep it simple.** If something cannot be put simply, include it in the normal technical
   wording, labelled "technical detail", rather than leaving it out. Simplifying is never a reason to omit a finding,
   a risk, a skipped item, or a failed check.
6. Keep a short status view when asked: done, running, next, blocked. Do not claim work is done that has not been verified.

Code, specs, ADRs and commit messages keep their normal precision; this rule is about replies to the operator.

## Agent Proactivity, Free Tooling & Tracking (operator, 2026-12-27; updated 2026-12-28)

- **Free & open-source tools only.** Never add paid SaaS tools, paid API tiers, or paid plugins without explicit operator approval.
- **Authority to build our own tooling.** Agents may proactively create and maintain specialized agent definitions (in `~/.gemini/config/agents/`), skills, and reusable helper scripts (such as `scripts/status.sh`, `scripts/new_connector.py`, and `scripts/discover_datagov.py`) whenever doing so improves data quality, speed, reliability, or usage efficiency.
- **Turn repeated work into a tool and a skill, without being asked (operator, 2027-01-01).** The second time you do the same work, before doing it by hand again:
  - A step with one right answer (compare, count, match by number, convert, list, merge) becomes a tested script in `scripts/` or a `research-db` command. Do not spend model time on it.
  - Work that needs judgement between such steps becomes a project skill: when to use it, the commands, a loop with a stated end, and when to stop and ask.
    Link it in `.claude/skills/` and name it under "Where things are". Extend an existing skill before adding one.
  - A skill that misled you is corrected in the same PR. Nothing repeated lives only on one machine or in a chat.
- **An error found in published data is written to `inventory/corrections/` with its source, never fixed by hand in the database (operator, 2027-01-01).**
  Use the `opendiscourse-corrections` skill. `research-db apply-corrections` applies them for everyone who loads the data (ADR 0018).
- **Backlog first (operator, 2027-01-02).** Replaces "proactive initiative" and "three recommendations in every reply".
  - Finish or fix what we have before adding anything: no new source, feature or study until the open "finish or fix" issues in Linear are done,
    unless the operator asks for it. At most two issues are `In Progress` at a time.
  - No routine recommendations. Raise something only when it is broken, risky, or needs the operator's decision. A real defect found on the way
    is fixed if it is small, otherwise it becomes one Linear issue.
  - Replies are short: what is done, what is next, what is needed from the operator.
- **Maintain GitHub and Linear together (operator, 2026-12-28).** Every meaningful piece of work must be kept current in **both**:
  - **GitHub** (source of truth for code, PRs, CI, and ADRs in `docs/DECISIONS.md` / `docs/adr/`). Always link PRs to their Linear issue.
  - **Linear** project **`opendiscourse.com` (`P-CLO-1`)** when connected via MCP: create issues for new workstreams, keep statuses accurate (`Backlog` / `Todo` / `In Progress` / `Done`), use priorities, labels, milestones, relationships, and post short comments at **each verified milestone** (not only PR open/close) with PR links and verified counts.
- **Tracking & validation logs.**
  - Repo plan log: `docs/TAKEOVER-PLAN.md` (goals, decisions, ordered work) + `inventory/dataset-roadmap.yaml`.
  - Repo progress log: `docs/log/` (dated notes of what changed and what was verified).
  - Automated truth gate: `inventory/checks.yaml` → `ingest.data_check` and `ingest.command_run`.
