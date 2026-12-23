# OpenDiscourse Investigative Explorer — Quickstart Guide

OpenDiscourse includes a **100% local, read-only Investigative Explorer** web portal and a **Read-Only Warehouse MCP Server** so any citizen, journalist, or AI assistant can explore politicians, organizations, bills, roll-call votes, campaign finance, PAC transfers, IRS Form 990 nonprofits, Senate LDA lobbying, federal grants, and bill clauses directly from your PostgreSQL warehouse.

- **Works 100% offline with zero AI keys.**
- **Zero Node.js required** — the frontend is pre-compiled into static assets served directly by Python/FastAPI.
- **Strictly read-only** — every database session runs with `default_transaction_read_only=on`.
- **Zero name-matching joins, zero opaque scores, zero verdict labels** — every dossier resolves strictly by official government identifier (`bioguide`, `ein`, `uei`, `senate_lda_registrant`, `senate_lda_client`, `ocd`, or federal bill key), separates direct PAC contributions (`24K`/`24Z`) from outside spending FOR (`24E`) and AGAINST (`24A`), and links straight to primary government sources.

---

## 1. Start the Investigative Explorer

Make sure your PostgreSQL database is running and migrations are up to date:

```bash
uv sync --locked
uv run alembic upgrade head
uv run research-db serve --host 127.0.0.1 --port 8080
```

Then open **http://127.0.0.1:8080** in your browser.

### What you can do in the Explorer
- Press **`/`** anywhere to jump straight to the unified search bar.
- Filter by **All Records**, **Politicians**, **Organizations**, **Bills**, or **Bill Clauses**.
- Open any **Politician Dossier** (federal `bioguide:...` or state `openstates:ocd-person/...`) to inspect 1980–2026 campaign finance, separated PAC direct contributions vs. outside spending FOR/AGAINST, optional cold-tier **Individual Donors**, state voting profiles, executive terms, sponsored bills, roll-call votes, committees, and a dated evidence timeline.
- Open any **Organization Dossier** to inspect IRS Form 990 history, Senate LDA lobbying filings and linked bills (`matched_by_identifier` vs. `ambiguous_congress`), and USAspending federal awards.
- Open any **Federal or State Bill Dossier** (e.g. `119 hr 1` or `SD HB 1174`) to inspect CRS summaries, extracted `U.S.C.` / `Pub. L.` / `$` appropriation citations, GovInfo XML bill clauses, state governor signings/vetoes/overrides, sponsors, actions, and roll-call votes.
- Click **Print / PDF** for a clean print-formatted dossier report, or **JSON** / **CSV Timeline** to export the verified records.
- Toggle **Dark / Light** mode in the top bar (defaults to dark investigative newsroom mode).

---

## 2. Optional: Enable Provider-Neutral Cited AI Briefs

The **Generate Cited AI Brief** button on any dossier is **100% optional**. When unconfigured, the Explorer works completely offline and shows structured warehouse data without errors.

To enable cited AI research briefs, set two environment variables (plus an API key for hosted providers) pointing at **any OpenAI-compatible `/v1/chat/completions` endpoint**:

### Option A: Local Ollama (100% private, free, no API key)
```bash
export OPENDISCOURSE_AI_BASE_URL="http://127.0.0.1:11434/v1"
export OPENDISCOURSE_AI_MODEL="llama3.1"
uv run research-db serve --host 127.0.0.1 --port 8080
```

### Option B: OpenAI, Gemini (OpenAI-compatible), or OpenRouter
```bash
export OPENDISCOURSE_AI_BASE_URL="https://api.openai.com/v1"
export OPENDISCOURSE_AI_MODEL="gpt-4o-mini"
export OPENDISCOURSE_AI_API_KEY="your-key-here"
uv run research-db serve --host 127.0.0.1 --port 8080
```

The AI brief generator sends **only the verified PostgreSQL dossier JSON** and instructs the model to cite primary-source URLs inline (`[1]`, `[2]`), keep PAC contributions separate from outside spending FOR/AGAINST, note all coverage gaps, and never emit verdict labels or single scores.

---

## 3. Connect AI Agents via the Read-Only Warehouse MCP Server

Any MCP-compatible client (**Claude Desktop, Claude Code, ChatGPT, Gemini CLI, Antigravity, Cursor, Codex**) can query your local OpenDiscourse warehouse safely through the built-in stdio MCP server:

```bash
uv run research-db mcp-serve
```

### Example MCP Client Configuration (`mcp.json` / `claude_desktop_config.json`)
```json
{
  "mcpServers": {
    "opendiscourse-warehouse": {
      "command": "uv",
      "args": [
        "--directory",
        "/path/to/opendiscourse",
        "run",
        "research-db",
        "mcp-serve"
      ]
    }
  }
}
```

### Allowlisted Read-Only MCP Tools
1. `get_warehouse_stats` — live warehouse coverage counts across all domains.
2. `search_entities` — unified search returning canonical official IDs (federal & state).
3. `get_person_dossier` — complete federal or state politician dossier by official ID (e.g. `bioguide:P000197` or `openstates:ocd-person/...`).
4. `get_person_individual_donors` — cold-tier FEC Schedule A individual contributor summary (cycle totals, top states, top employers/occupations, and `52 U.S.C. 30111(a)(4)` notice) via DuckDB over Zstd Parquet.
5. `get_organization_dossier` — complete organization dossier by official ID (e.g. `ein:...`, `uei:...`, `senate_lda_registrant:...`).
6. `get_bill_dossier` — federal bill dossier with clauses, citations, sponsors, actions, and votes.
7. `get_state_bill_dossier` — state/territory bill dossier from OpenStates with governor signings/vetoes/overrides, sponsors, actions, and votes.
8. `search_bill_clauses` — full-text search across GovInfo federal bill clauses with highlighted excerpts.

---

## 3b. Optional: Cold-Tier FEC Individual Contributions (Parquet + DuckDB)

To explore itemized FEC individual donations without bloating PostgreSQL, install the `analytics` extra and stream one or more election cycles into compressed Zstd Parquet partitions:

```bash
uv sync --extra analytics
uv run research-db build-marts --select mart_member_fec_committees
uv run research-db load-fec-indiv --cycle 2026
# Or load all 24 cycles (1980-2026), skipping already-verified partitions:
uv run research-db load-fec-indiv --all-cycles
```

Once at least one cycle is loaded under `DATA_ROOT/cold/fec_indiv/`, the **Individual Donors (Cold Tier)** tab in every federal Politician Dossier and the `get_person_individual_donors` MCP tool activate automatically. Notice `52 U.S.C. 30111(a)(4)`: FEC contributor names and addresses may never be sold or used for commercial solicitation or fundraising.

---

## 4. Rebuilding the Frontend (Contributors Only)

Citizens do **not** need Node.js to run the Explorer. Contributors modifying the UI in `web/` can rebuild the pre-compiled static bundle with:

```bash
cd web
npm install
npm run build
```

This compiles `web/src/` into `src/opendiscourse_research/web/static/`.
