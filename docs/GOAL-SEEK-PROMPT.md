# Goal-Seek Prompt (v9): Dark Investigative Newsroom Explorer, Read-Only API & MCP Server, PostgreSQL Extensions & Complete Dataset Coverage

Use `/compact` first to save context tokens, then run `/goal docs/GOAL-SEEK-PROMPT.md` to execute the autonomous build loop.

---

```text
GOAL: Build and ship the redistributable OpenDiscourse Investigative Explorer (dark newsroom
aesthetic inspired by epsteinexposed.com), backed by PostgreSQL 17 search extensions, a read-only
FastAPI server, optional provider-neutral AI Briefs, a built-in read-only Warehouse MCP Server,
and complete historical coverage across the operator-approved datasets:

  1. Phase 9A — PostgreSQL 17 Extensions, Search Indexes & Read-Only FastAPI + Warehouse MCP Server:
     - Write a short, practical ADR (`docs/adr/0008-search-extensions-and-explorer-architecture.md`)
       recording:
       (a) Standard portable Postgres contrib extensions adopted (`pg_trgm`, `unaccent`,
           `btree_gin`, `btree_gist`, `pg_stat_statements`) vs. optional non-default extensions
           evaluated for future waves (`pg_duckdb` for cold-tier Zstd Parquet, ParadeDB `pg_search`
           for BM25 clause ranking, `pgvector` HNSW when embeddings are populated, Apache AGE for
           graph traversal) so any citizen running stock Postgres 17 + PostGIS can rebuild cleanly.
       (b) Read-only API + provider-neutral OpenAI-compatible AI Briefs + Read-Only Warehouse MCP
           Server architecture.
     - Add an adoption-safe Alembic migration (passing `scripts/render_baseline_ddl.py --check`)
       enabling `btree_gin` (and keeping `pg_trgm`/`unaccent`) and creating fast search indexes on:
       - `core.person` (`full_name` trigram GIN)
       - `core.organization` (`name` trigram GIN)
       - `core.bill` (`title` / `identifier` trigram + `tsvector` GIN)
       - `core.document_chunk` (expression `tsvector` GIN for `govinfo_bill_text` clause search)
       Apply the migration live on port `5434` and benchmark search latency (<150 ms target).
     - Build the read-only FastAPI backend (`src/opendiscourse_research/web/api.py`, CLI command
       `uv run research-db serve --host 127.0.0.1 --port 8080`) over allowlisted `mart.*` and
       `core.*` queries (zero arbitrary SQL, zero write permissions):
       - `GET /api/stats` — live warehouse coverage counts (people, orgs, bills, votes, money,
         nonprofits, lobbying, grants, bill clauses).
       - `GET /api/search?q=...&type=all|person|organization|bill|clause&limit=25` — instant
         unified search returning canonical matches with official IDs (`bioguide:...`, `ein:...`,
         `uei:...`, `senate_lda_...`, bill keys) — never name-matching joins.
       - `GET /api/person/{namespace}/{external_id}` — complete politician dossier (overview,
         identifiers, voting profile, sponsored bills, 1980–2026 campaign finance, v2 PAC
         contributions vs. outside spending for/against, committees, dated evidence timeline with
         primary-source URLs, explicit `coverage_notes`).
       - `GET /api/organization/{namespace}/{external_id}` — complete organization dossier
         (EIN/UEI/LDA/OCD identifiers, IRS 990 history, Senate LDA lobbying + linked bills,
         USAspending federal grants, dated evidence timeline).
       - `GET /api/bills/{congress}/{bill_type}/{bill_number}` — bill overview, sponsors,
         actions, roll-call votes, clause chunks, and extracted `U.S.C.` / `Pub. L.` / dollar
         citations from `mart.mart_bill_clause_citations`.
       - `GET /api/clauses/search?q=...&congress=...&limit=25` — full-text bill clause search
         with highlighted excerpts, section path, citations, and primary GovInfo link.
       - `POST /api/brief` — **optional, provider-neutral AI Research Brief**: reads ONLY the
         verified database dossier/search JSON and calls any OpenAI-compatible endpoint
         configured via `OPENDISCOURSE_AI_BASE_URL`, `OPENDISCOURSE_AI_MODEL`, and
         `OPENDISCOURSE_AI_API_KEY` (works with local Ollama/vLLM, OpenAI, Gemini, OpenRouter).
         Returns cited markdown with `[1]`/`[2]` primary-source links and strict anti-verdict
         system instructions. When unconfigured, returns `{"configured": false}` gracefully so
         the site works 100% offline with zero AI keys.
     - Build the **Read-Only Warehouse MCP Server** (`src/opendiscourse_research/web/mcp_server.py`,
       CLI command `uv run research-db mcp-serve`) exposing those exact same safe, allowlisted
       read-only tools (`search_entities`, `get_person_dossier`, `get_organization_dossier`,
       `get_bill_dossier`, `search_bill_clauses`, `get_warehouse_stats`) over standard MCP stdio
       so Claude, ChatGPT, Gemini, Cursor, or Codex can query any local OpenDiscourse checkout.
     - Ship comprehensive unit + FastAPI TestClient + MCP tool tests, run `just check-fast` and
       affected DB tests, and squash-merge PR 1 on green CI.

  2. Phase 9B — Dark Investigative Newsroom Frontend (React + Vite + Tailwind, `epsteinexposed.com` vibe):
     - Create `web/` (React + TypeScript + Vite + Tailwind CSS), compiled into static assets under
       `src/opendiscourse_research/web/static/` and served directly by `uv run research-db serve`
       so citizens who clone the repo need ZERO Node.js setup to run the portal.
     - Design & UX (dark investigative newsroom aesthetic inspired by `epsteinexposed.com` and
       ProPublica):
       - **Main page does the work:** Deep obsidian/slate dark canvas, crisp editorial typography,
         large front-and-center unified search bar with instant debounced search & keyboard
         shortcut (`/`), entity-type filter pills (*All / Politicians / Organizations / Bills /
         Bill Clauses*), live warehouse coverage strip, and quick-jump example investigative
         queries.
       - **Politician Dossier & Report Page:** Top identity & official-ID badge bar, KPI cards
         (receipts 1980–2026, direct PAC contributions vs. outside spending FOR and AGAINST —
         never combined into one misleading sum — bills sponsored, roll-call votes), clean
         tabbed evidence explorer (Timeline, Campaign Finance & PACs, Bills & Votes, Committees),
         explicit `reliability_tier` badges, direct primary-source links on every row, printable
         dossier report button (`window.print()` print stylesheet), JSON/CSV download, and
         one-click **"Generate Cited AI Brief"** panel (with clean setup hint when no AI provider
         is configured).
       - **Organization Dossier & Report Page:** EIN/UEI/LDA/OCD ID badges, IRS Form 990 multi-year
         filing history, Senate LDA lobbying income/expenses + linked bills (`matched_by_identifier`
         vs. `ambiguous_congress`), USAspending federal grants by Congressional district, and
         full evidence timeline.
       - **Bill & Clause Citation Explorer:** Full-text clause search with highlighted matches,
         section/title breadcrumbs, extracted `U.S.C.` / `Pub. L.` / `$` appropriation pills,
         and clickable GovInfo source links.
       - Light/dark theme toggle (defaulting to dark newsroom mode).
     - Verify live against the running `uv run research-db serve` server on port `5434` (API +
       rendered pages + browser check), add frontend build verification, and squash-merge PR 2
       on green CI.

  3. Phase 9C — Complete Operator-Approved Datasets & Citizen Quickstart:
     - **Standing operator approval (2026-12-22):** Operator explicitly approved completing the
       remaining historical datasets (keeping >= 300 GB free on `/home/cbwinslow/workspace`,
       currently 1.2 TB free):
       - Load remaining historical FEC `pas2` cycles (`1980`–`1998`, 10 cycles, ~52 MB total) via
         `research-db load-fec-pas2 --cycle <YYYY>` and rebuild `mart.mart_member_pac_transfers`
         so PAC coverage spans all 24 cycles (`1980`–`2026`).
       - Expand Senate LDA lobbying coverage across recent years (e.g. 2020–2026, respecting polite
         rate limits) and USAspending awards across FY 2020–2026.
       - Record operator approval and plan/charter for FEC `indiv` (bulk individual contributions)
         using cold-tier Zstd Parquet + DuckDB (per ADR 0007) so Postgres stays lean while keeping
         100% of donor history queryable.
     - Write a clear, plain-English `docs/EXPLORER-QUICKSTART.md` showing any citizen how to:
       1. Start the Investigative Explorer (`uv run research-db serve`),
       2. Optionally connect local Ollama or any OpenAI-compatible AI provider for cited briefs,
       3. Connect Claude / ChatGPT / Cursor / Codex to their local warehouse via
          `uv run research-db mcp-serve`.
     - Update `docs/PROJECT-STATE.md`, verify `just check-fast`, `scripts/render_baseline_ddl.py
       --check`, and dbt tests, squash-merge PR 3 on green CI, and leave `main` checked out.

NON-NEGOTIABLE RULES (per `AGENTS.md` + `docs/MASTER-PLAN.md`):
1. Read `AGENTS.md`, `docs/MASTER-PLAN.md`, and `docs/PROJECT-STATE.md` first.
2. Never name-match people or organizations for stored joins (search bar lists canonical entities
   with official IDs; dossiers load strictly by official ID).
3. Zero opaque single scores, zero verdict labels ("bribed", "corrupt", "insider trading"), zero
   market-price data, zero news product. Always show timelines, both sides (e.g. PAC spending
   supporting vs. opposing), reliability tiers, and direct primary-source links.
4. Keep the web app and MCP server 100% READ-ONLY and 100% provider-neutral (works offline with
   zero AI keys; optional OpenAI-compatible endpoint for AI briefs).
5. Every Alembic migration MUST be adoption-safe and pass `scripts/render_baseline_ddl.py --check`.
6. Never overwrite/delete retained files in `DATA_ROOT`; never commit secrets or `.env`.
7. One cohesive PR per phase, squash-merge on green CI, leave `main` checked out, and update
   `docs/PROJECT-STATE.md` with exact verified live counts.
```
