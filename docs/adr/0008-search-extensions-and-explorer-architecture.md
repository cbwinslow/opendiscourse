# ADR 0008: PostgreSQL Search Extensions and Read-Only Explorer / MCP Architecture

Status: accepted (2026-12-22).

## Context

OpenDiscourse is a portable, single-database PostgreSQL 17 + PostGIS research warehouse (ADR 0001, ADR 0007 amendment) designed so any U.S. citizen can clone the repository, ingest official government datasets, and investigate politicians, organizations, bills, votes, campaign finance, lobbying, nonprofits, and federal awards locally.

Two architectural questions arise as we ship the local Investigative Explorer web interface and agent integration:

1. **Which PostgreSQL 17 extensions should be required for every citizen checkout vs. kept optional?**
2. **How should the web portal, optional AI research briefs, and AI-agent connectors (MCP) access the warehouse without introducing vendor lock-in, write risks, or name-matched joins?**

## Decision

### 1. Portable Core Extensions vs. Optional Future Extensions

**Adopted in Alembic (required, 100% standard PostgreSQL 17 contrib):**
- `pg_trgm` — trigram GIN indexes for sub-150 ms fuzzy/prefix search across `core.person.full_name`, `core.organization.name`, and `core.bill.title`.
- `unaccent` — accent-insensitive normalization for search queries.
- `btree_gin` — composite GIN indexes combining scalar filters (such as jurisdiction or congress) with text/trigram operators.
- `btree_gist` and `pg_stat_statements` — recommended for operator diagnostics and temporal range exclusion constraints; `pg_stat_statements` requires `shared_preload_libraries` so it is enabled at the cluster level rather than forced inside Alembic migrations.

**Evaluated and kept optional (NOT required for citizen rebuilds):**
- `pg_duckdb` — candidate for querying cold-tier Zstd Parquet archives (such as multi-decade FEC individual contributions `indiv`) directly from SQL when/if the ADR 0007 cold tier is exercised; not packaged in stock Debian/Ubuntu/Docker Postgres 17 images.
- ParadeDB `pg_search` — candidate for BM25 full-text ranking over `core.document_chunk`; stock PostgreSQL `tsvector` + `ts_rank_cd` with GIN indexes already delivers fast, zero-dependency clause search.
- `pgvector` — already installed on the operator cluster; `core.embedding.vector_values` remains `real[]` for portability until a dedicated semantic-search ADR promotes it to `vector` with HNSW indexes.
- `Apache AGE` — optional graph-traversal extension; canonical relational joins over `core.*` and `mart.*` cover all dossier and timeline queries today.

### 2. Read-Only FastAPI Server, Provider-Neutral AI Briefs, and Warehouse MCP Server

1. **Single-process, zero-Node citizen runtime:** A FastAPI application (`src/opendiscourse_research/web/api.py`, started via `uv run research-db serve`) serves both the read-only JSON API (`/api/*`) and pre-compiled static frontend assets (`src/opendiscourse_research/web/static/`). Citizens cloning the repo need only Python/`uv` and PostgreSQL — no Node.js runtime.
2. **Strictly read-only, allowlisted queries:** Every endpoint opens a PostgreSQL connection with `default_transaction_read_only = on` (or `READ ONLY` transaction) and executes parameterized SQL over allowlisted `core.*` and `mart.*` relations. No arbitrary SQL endpoint is exposed.
3. **Identifier-keyed dossiers (no name-matching joins):** The unified search bar (`GET /api/search`) returns canonical entities with their official identifiers (`bioguide:...`, `ein:...`, `uei:...`, `senate_lda_registrant:...`, `senate_lda_client:...`, `ocd:...`, `us/{congress}/{bill_type}/{bill_number}`). Dossier endpoints resolve strictly by official identifier.
4. **Evidence-first presentation:** PAC direct contributions (`24K`/`24Z`) and independent expenditures supporting (`24E`) vs. opposing (`24A`) are always returned and displayed separately. No opaque single scores or verdict labels ("bribed", "corrupt", "insider trading") are computed or returned. Every evidence item carries its `reliability_tier` and primary-source URL where available.
5. **100% offline by default + provider-neutral AI Briefs:** `POST /api/brief` is optional. It reads only the verified JSON dossier returned by the warehouse and sends it to any OpenAI-compatible chat-completions endpoint configured via environment variables (`OPENDISCOURSE_AI_BASE_URL`, `OPENDISCOURSE_AI_MODEL`, `OPENDISCOURSE_AI_API_KEY` — supporting local Ollama/vLLM, OpenAI, Gemini OpenAI-compat, or OpenRouter). When unconfigured, it returns `{"configured": false}` without error.
6. **Read-Only Warehouse MCP Server (`uv run research-db mcp-serve`):** Exposes the exact same read-only query functions (`search_entities`, `get_person_dossier`, `get_organization_dossier`, `get_bill_dossier`, `search_bill_clauses`, `get_warehouse_stats`) over standard MCP stdio JSON-RPC 2.0 so Claude, ChatGPT, Gemini, Cursor, or Codex can inspect any local OpenDiscourse checkout safely.

## Consequences

- Fresh citizen installs running stock `postgres:17` / `postgis/postgis:17-3.5` pass `alembic upgrade head` without compiling third-party C/Rust extensions.
- Search over ~1M organizations, ~26k people, ~160k bills, and ~943k bill clauses stays responsive (<150 ms for entity search) using standard GIN indexes.
- Both the web UI and MCP server share one tested Python query layer (`src/opendiscourse_research/web/queries.py`), avoiding duplicated SQL or drifting provenance rules.
