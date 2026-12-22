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
- Open any **Politician Dossier** to inspect 1980–2026 campaign finance, separated PAC direct contributions vs. outside spending FOR/AGAINST, sponsored bills, roll-call votes, committees, and a dated evidence timeline.
- Open any **Organization Dossier** to inspect IRS Form 990 history, Senate LDA lobbying filings and linked bills (`matched_by_identifier` vs. `ambiguous_congress`), and USAspending federal awards.
- Open any **Bill Dossier** to inspect CRS summaries, extracted `U.S.C.` / `Pub. L.` / `$` appropriation citations, GovInfo XML bill clauses, sponsors, actions, and roll-call votes.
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
2. `search_entities` — unified search returning canonical official IDs.
3. `get_person_dossier` — complete politician dossier by official ID (e.g. `bioguide:P000197`).
4. `get_organization_dossier` — complete organization dossier by official ID (e.g. `ein:...`, `uei:...`, `senate_lda_registrant:...`).
5. `get_bill_dossier` — federal bill dossier with clauses, citations, sponsors, actions, and votes.
6. `search_bill_clauses` — full-text search across GovInfo federal bill clauses with highlighted excerpts.

---

## 4. Rebuilding the Frontend (Contributors Only)

Citizens do **not** need Node.js to run the Explorer. Contributors modifying the UI in `web/` can rebuild the pre-compiled static bundle with:

```bash
cd web
npm install
npm run build
```

This compiles `web/src/` into `src/opendiscourse_research/web/static/`.
