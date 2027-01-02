# 2027-01-02 — Unified Dataset Browser (Phase 1)

- Created design doc `docs/superpowers/specs/2027-01-02-unified-dataset-browser-design.md` covering the 5-phase extensible Explorer framework (Dataset Browser, Catalog Adapters, Legal Document Reader, User Settings/Reporting, Ops/Management).
- Created Linear epic `CLO-372` (`opendiscourse.com` / `P-CLO-1`) with sub-issues `CLO-373` through `CLO-377`.
- Built Phase 1 in isolated worktree `od-wt-dataset-browser` (branch `feat/unified-dataset-browser`):
  - `src/opendiscourse_research/web/datasets.py`: polymorphic `DatasetAdapter` protocol, `InternalDatasetAdapter` (reuses `find_dataset.py` + live `ingest.run`/`ingest.data_check`), `PublishedDatasetAdapter` (over `catalog.published_dataset`), faceted `browse_datasets`, `get_dataset_detail`, and allowlisted read-only `preview_table`.
  - `src/opendiscourse_research/web/api.py`: added `/api/datasets/browse`, `/api/datasets/detail/{kind}/{dataset_id}`, and `/api/datasets/preview/{schema}/{table}`.
  - `web/src/components/DatasetBrowser.tsx`, `web/src/api.ts`, `web/src/App.tsx`: added `/datasets`, `/datasets/:kind/:id`, and `SettingsDrawer` stub (`localStorage`).
  - `tests/test_web_datasets.py`: unit tests for adapters, `UndefinedTable` warning, detail lookup, allowlist validation, JSON serialization, and API routes.
