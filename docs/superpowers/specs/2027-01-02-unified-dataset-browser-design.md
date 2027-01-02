# Unified Dataset Browser & Extensible Explorer Framework — Design

**Date:** 2027-01-02  
**Branch:** `feat/unified-dataset-browser` (worktree: `od-wt-dataset-browser`)  
**Status:** Phase 1 in progress; Phases 2–5 tracked in Linear (`P-CLO-1` / `opendiscourse.com`)

---

## 1. Intent & Why

OpenDiscourse already holds ~60% of the metadata and status needed to browse both **ingested warehouse datasets** and **external federal publisher catalogs**, spread across four places:

1. `inventory/` (`sources.yaml`, `dataset-roadmap.yaml`, `candidate-datasets.yaml`, `charters/`, `fields/`, `docs/datasets/`) via `find_dataset.py` & `dataset_board.py`.
2. `catalog.published_dataset` (28 federal publishers' DCAT-US `data.json` lists) via `scripts/search_catalogs.py` & `PublishedDatasetsConnector`.
3. `catalog.resource` / `catalog.resource_field` / `catalog.basket` (ACS tables, FRED series) via `browser.py`.
4. `ingest.run` / `ingest.command_run` / `ingest.data_check` via `web/progress.py`.

Operators and researchers need **one unified, extensible web framework** inside the existing read-only FastAPI + React Explorer (`research-db serve`) that:
- Shows internal ingested datasets and external published datasets side by side under a **single polymorphic contract**.
- Lets users filter, search, drill down into metadata/fields/join-keys/status, and safely preview sample rows of ingested tables.
- Establishes clean extension seams so future modules plug in cleanly without rewriting the shell:
  1. **Legal Document Reader** (clickable Wikipedia-style entity/citation links: `U.S.C.`, `Pub. L.`, bills, people, agencies, with hover tooltip previews/definitions and optional AI summaries).
  2. **Reporting & Views** (saved parameterised queries/marts, pinned charts, CSV/JSON export).
  3. **Modifiable User Settings** (UI drawer/panel backed by `localStorage` + optional backend defaults: preview row limit, default sort/filters, visible columns, theme, optional AI endpoint/model preferences).
  4. **Ops & Management Pages** (timers/cron jobs, `ingest.command_run`, `ingest.span` / OpenTelemetry performance waterfall, error logs, anomalies).

---

## 2. Goals, Non-Goals, Anti-Goals

### Goals (Phase 1 — Built Now in Worktree)
- Polymorphic backend adapter module `src/opendiscourse_research/web/datasets.py` normalizing every dataset source into one shared shape:
  - `DatasetCard` (summary row for list/grid browsing): `uid`, `kind` (`internal` | `published` | `catalog_resource`), `source_group`, `id`, `title`, `summary`, `status` (`stored` | `partial` | `planned` | `candidate` | `excluded` | `published` | `available`), `status_label`, `publisher`, `modified`, `years`, `formats`, `join_keys`, `tables`, `field_count`, `has_preview`, `url`.
  - `DatasetDetail` (full drill-down): everything on the card plus `fields` (name, status, tables, description/reason), `guides`, `load_state` (from `ingest.run` / `ingest.data_check` when available), `file_urls`, `licence`, `access`, `raw_metadata` (collapsible).
- New **strictly read-only** API endpoints in `src/opendiscourse_research/web/api.py`:
  - `GET /api/datasets/browse` — unified, filterable, paginated list across `internal` (from `inventory/` + `docs/datasets/`) and `published` (from `catalog.published_dataset`). Supports `q`, `kind`, `status`, `catalog`, `join_key`, `limit`, `offset`. Returns `{items, total, facets: {kinds, statuses, catalogs, join_keys}, warnings}`.
  - `GET /api/datasets/detail/{kind}/{dataset_id}` — polymorphic drill-down detail for one dataset (internal or published).
  - `GET /api/datasets/preview/{schema}/{table}` — safe, **allowlisted** row preview (max 100 rows, default 25) for schemas `core`, `fact`, `mart`, `catalog` only. Uses `psycopg.sql.Identifier` and verifies the table exists in `pg_catalog` before querying. Never accepts raw SQL.
- React UI inside `web/src/`:
  - New **Datasets** tab/route (`/datasets` and `/datasets/:kind/:id`) in `App.tsx`, reusing the existing dark/light newsroom theme and CSS variables.
  - Faceted filter bar (search, kind: All / Ingested & Planned / Published Catalogs, status, agency catalog, join key).
  - Drill-down page showing status badge, publisher metadata, join keys, formats, fields table, guides, direct source links, collapsible raw metadata, and an **on-demand Data Preview** table for any ingested table with column names, types, estimated row count, and CSV download of the preview.
  - Lightweight **Settings** drawer stub (`localStorage`) so users can already tweak preview row limit and page size, designed to grow in Phase 4.
- Reuses existing `find_dataset.py`, `dataset_board.py`, and `repositories/published_datasets.py` — no duplicated YAML/SQL logic.
- Full unit tests (`tests/test_web_datasets.py`) runnable with `just check-fast` (no live DB required for unit tests via fake connection).

### Non-Goals (Phase 1)
- Triggering downloads or ingestion from the web UI (keeps the Explorer strictly read-only).
- Arbitrary SQL query execution.
- Live network fetching inside `GET /api/datasets/detail` for un-ingested URLs (future opt-in action).
- Rewriting existing dossier pages (`PersonDossier`, `OrganizationDossier`, `BillDossier`).

### Anti-Goals
- No name-matching joins.
- No opaque single scores or verdict labels.
- No silently swallowed database or schema errors (explicit warnings/status codes when `catalog.published_dataset` is missing or empty).

---

## 3. Approaches Considered

- **Option A — Extend the existing FastAPI + React web portal (`/datasets` & `/datasets/:kind/:id`)** *(Chosen)*
  - Reuses `research-db serve`, offline static build, existing CSS theme, `Progress` status model, and `/api/datasets/search`.
  - Best UX for wide preview tables, faceted filtering, shareable URLs, and future Reader/Ops/Reporting extensions.
  - Trade-off: Requires `npm run build` in `web/` when updating UI assets.
- **Option B — Extend the terminal browser (`browser.py` / `textual`)**
  - Not chosen now: pure Python and faster to sketch, but poor for wide table previews, hyperlinked legal reading, tooltips, and rich dashboards. Revisit if operators ask for a headless SSH TUI companion.

---

## 4. Extensible Architecture (Phases 1–5)

```text
src/opendiscourse_research/web/
├── api.py              # FastAPI routes (read-only)
├── datasets.py         # Phase 1: Polymorphic DatasetAdapter protocol + internal & published adapters + safe table preview
├── progress.py         # Existing: ingest.run / command_run / data_check (foundation for Phase 5 Ops)
├── brief.py            # Existing: optional provider-neutral AI brief (foundation for Phase 3 Reader summaries)
├── queries.py          # Existing: entity dossiers
├── census.py / series.py / studies.py
└── (future modules)
    ├── catalog_adapters.py  # Phase 2: Congress.gov, GovInfo, FRED, CBO, FBI CDE, BEA, BLS, Treasury
    ├── reader.py            # Phase 3: Legal citation tokenizer & entity resolver (U.S.C., Pub. L., bills, people)
    └── ops.py               # Phase 5: ingest.span waterfall, command_run error log, timer status
```

Frontend (`web/src/`):
- **Shared shell** (`App.tsx`): top navigation bar for `Search` · `Datasets` · `What is loaded` · `Settings` (drawer) · `Theme`.
- **Feature modules** (`components/`): `DatasetBrowser.tsx` (list + facets + detail + preview), plus future `LegalReader.tsx`, `OpsDashboard.tsx`, `SavedViews.tsx`.

---

## 5. Verification Plan

1. `uv run ruff check src/opendiscourse_research/web/datasets.py src/opendiscourse_research/web/api.py tests/test_web_datasets.py`
2. `uv run pytest tests/test_web_datasets.py tests/test_web_explorer.py tests/test_find_dataset.py`
3. `cd web && npm run build` (verifies TypeScript + Vite build compiles cleanly into `src/opendiscourse_research/web/static/`).
