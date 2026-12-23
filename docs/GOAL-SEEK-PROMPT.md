# Goal-Seek Prompt (v10): Instant Bill Citations & Browser UI Polish, State-Level OpenStates Dossiers, and Cold-Tier FEC Individual Contributions (Parquet/DuckDB)

Use `/compact` first if needed to save context tokens, then run `/goal docs/GOAL-SEEK-PROMPT.md` to execute the autonomous build loop.

---

```text
GOAL: Execute the next three high-leverage phases of the OpenDiscourse Investigative Explorer and
cold-tier accountability warehouse, delivering each phase as a clean, CI-green, squash-merged PR
verified live against the port-5434 PostgreSQL 17 database:

  1. Phase 10A — Instant Bill Citations (<1s) & Live Browser Visual QA / Polish:
     - Materialize `mart.mart_bill_clause_citations` in `dbt/models/marts/mart_bill_clause_citations.sql`
       as a table (instead of an unmaterialized regex-scanning view) with `post_hook` indexes on
       `(congress, bill_type, bill_number)` and `(citation_type, normalized_citation)`.
       Rebuild safely using `dbt run --select mart_bill_clause_citations+` (note the `+` so no
       downstream views are dropped) and run `dbt test --select mart_bill_clause_citations`.
     - Benchmark `get_bill_dossier(119, "hr", "1")` live against port `5434` and verify cold/warm
       latency drops from ~14s to <1s.
     - Start `uv run research-db serve --host 127.0.0.1 --port 8080` and perform a real visual +
       interactive browser verification (via the `browser` subagent) across:
       (a) Landing page (dark newsroom aesthetic, live coverage strip, instant search bar `/`
           shortcut, filter pills, example queries),
       (b) Politician Dossier (e.g., `bioguide/P000197` — verify official IDs, 1980–2026 campaign
           finance, strict separation of direct PAC contributions `24K`/`24Z` vs. outside spending
           FOR `24E` and AGAINST `24A`, votes, committees, timeline, CSV/JSON export, AI Brief
           unconfigured notice),
       (c) Organization Dossier (e.g., American Red Cross — IRS 990, Senate LDA + linked bills,
           USAspending grants),
       (d) Bill Dossier (e.g., 119th `hr` `1` — CRS summary, fast filterable `U.S.C.`/`Pub. L.`/`$`
           citations, GovInfo clauses, sponsors, actions, votes),
       (e) Dark/light theme toggle and responsive layout.
     - Fix any visual, layout, error-handling, or UX issues discovered during browser QA, rebuild
       `src/opendiscourse_research/web/static/`, update tests in `tests/test_web_explorer.py`,
       run `just check-fast` + `scripts/render_baseline_ddl.py --check`, and squash-merge PR 1 on
       green CI.

  2. Phase 10B — State-Level OpenStates Dossiers (Legislators, Governors & State Bills) in Explorer & MCP:
     - Extend `src/opendiscourse_research/web/queries.py`, `api.py`, and `mcp_server.py` (strictly
       read-only, parameterized, official-ID joins only):
       - Enrich `get_person_dossier` so `openstates` (and dual federal+state) people include:
         - State voting profiles from `mart.mart_state_member_voting_profile` (by jurisdiction,
           session, chamber, attendance, yea/nay/not-voting),
         - Executive/governor terms from `mart.mart_executive_terms`,
         - Governor bill actions (signings, vetoes, overrides) from `mart.mart_governor_bill_actions`,
         - Sponsored state bills and recent state roll-call votes.
       - Add a read-only state bill dossier endpoint:
         `GET /api/state-bills/{jurisdiction}/{session}/{bill_type}/{bill_number}`
         (returning bill metadata, sponsors, actions with governor sign/veto/override highlights,
         and roll-call votes) and expose it in `search_entities` (with clear federal vs. state
         jurisdiction badges) and as MCP tool `get_state_bill_dossier`.
     - Update the React frontend (`web/src/`) so:
       - Search results clearly distinguish Federal vs. State politicians, governors, and state
         bills (with state jurisdiction pill, e.g. `CA`, `TX`, `NY`),
       - Politician Dossier renders state voting history, governor executive terms, and governor
         bill actions cleanly alongside (or instead of, for state-only officials) federal tabs,
       - Clicking a state bill opens a dedicated State Bill Dossier view showing actions, governor
         vetoes/signings, sponsors, and roll-call votes.
     - Rebuild `src/opendiscourse_research/web/static/`, add thorough unit + FastAPI TestClient +
       MCP tests, verify live against port `5434` (including real state legislators, governors, and
       state bills), run `just check-fast`, and squash-merge PR 2 on green CI.

  3. Phase 10C — Cold-Tier FEC Individual Contributions (`indiv`) Parquet + DuckDB Connector & Dossier Integration:
     - Implement `FecIndivParquetConnector` strictly following
       `inventory/charters/fec.individual_contributions.yaml` and ADR 0007
       (`docs/adr/0007-coverage-first-and-storage-tiers.md`):
       - Resumable HTTP download from `https://www.fec.gov/files/bulk-downloads/{cycle}/indiv{yy}.zip`
         into `DATA_ROOT`, recording SHA-256 + metadata in `ingest.artifact` and enforcing the
         capacity gate (>= 300 GB free on `DATA_ROOT` before each cycle).
       - Stream-parse pipe-delimited Schedule A rows inside `indiv{yy}.zip` directly into atomic,
         Zstd-compressed Parquet partitions under `DATA_ROOT/cold/fec_indiv/cycle=YYYY/` (never
         loading raw rows into `stage.fec_row` JSONB so Postgres stays lean).
       - Verify partition row counts match raw zip line counts, preserve `memo_cd` (excluding
         `memo_cd = 'X'` from aggregate dollar totals), parse `transaction_dt` safely, and NEVER
         name-match individual contributors to `core.person`.
       - Wire CLI command `uv run research-db load-fec-indiv --cycle <YYYY>` (and `--cycles` /
         `--all-cycles` with resume skipping already-verified cycles).
     - Build a read-only DuckDB query helper (`src/opendiscourse_research/web/cold_fec.py`) that:
       - Queries `DATA_ROOT/cold/fec_indiv/cycle=*/part-*.parquet` for a politician's linked FEC
         committee IDs (`cmte_id` via `core.organization_identifier` / FEC `ccl` — zero name
         matching), returning per-cycle itemized totals, top contributor states, top reported
         employers/occupations, and the mandatory `52 U.S.C. 30111(a)(4)` non-commercial notice.
       - Degrades cleanly (`{"available": false, ...}`) when `duckdb` is not installed or no cold
         Parquet partitions exist locally, so CI (`uv sync --locked`) and minimal citizen setups
         work with zero errors.
     - Expose `GET /api/person/{namespace}/{external_id}/individual-donors` (and matching MCP tool
       `get_person_individual_donors`) + an "Individual Donors" panel/tab in `PersonDossier.tsx`
       showing the statutory notice and breakdown when cold-tier data is present.
     - Execute a live load of recent cycles (`2024`, `2026`, plus additional historical cycles as
       time/disk allow while maintaining >= 300 GB free), verify live queries on port `5434` +
       DuckDB, update `inventory/charters/fec.individual_contributions.yaml` (`status: active`),
       `docs/EXPLORER-QUICKSTART.md`, and `docs/PROJECT-STATE.md`.
     - Run `just check-fast`, affected DB tests, and `scripts/render_baseline_ddl.py --check`,
       squash-merge PR 3 on green CI, and leave `main` checked out.

NON-NEGOTIABLE RULES (per `AGENTS.md` + `docs/MASTER-PLAN.md`):
1. Read `AGENTS.md`, `docs/MASTER-PLAN.md`, and `docs/PROJECT-STATE.md` first; run `git pull --ff-only`
   before creating each PR branch.
2. Never name-match people or organizations for stored joins (dossiers and cold-tier donor lookups
   join strictly by official government IDs: BioGuide, OpenStates, FEC candidate/committee IDs,
   EIN, UEI, LDA IDs).
3. Zero opaque single scores, zero verdict labels ("bribed", "corrupt", "insider trading"), zero
   market-price data, zero news product. Always separate direct PAC contributions (`24K`/`24Z`)
   from outside spending FOR (`24E`) and AGAINST (`24A`). Always attach the `52 U.S.C. 30111(a)(4)`
   notice on FEC individual contributor summaries/exports.
4. Keep the web API and Warehouse MCP server 100% read-only (`default_transaction_read_only=on`,
   parameterized queries, statement timeout) and 100% provider-neutral (works offline with zero
   AI keys and zero Node.js required for end-user citizens).
5. Rebuild single dbt marts with `dbt run --select <name>+` (with `+`) so downstream views are
   never dropped.
6. Never overwrite or delete retained artifact files in `DATA_ROOT`. Enforce >= 300 GB free on
   `/home/cbwinslow/workspace` before large bulk downloads.
7. Never delegate to Antigravity/Gemini ("AGY"). Never run DB tests with `-n`.
8. Check CI (`Test/fast` and `Test/test`) on every PR, fix any failures cleanly, squash-merge with
   subject ending `(#N)`, and leave `main` checked out when finished.
```
