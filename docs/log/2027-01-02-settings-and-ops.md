# 2027-01-02 — Phase 4 Settings/Saved Views & Phase 5 Ops/Telemetry (CLO-376, CLO-377)

- Added `src/opendiscourse_research/web/ops.py` (read-only telemetry over `ingest.command_run`, `ingest.span`, and `ingest.data_check`) with explicit `UndefinedTable` warnings.
- Added `GET /api/ops/overview` and `GET /api/ops/commands/{command_id}/spans` to `src/opendiscourse_research/web/api.py`.
- Added `web/src/components/OpsPage.tsx` (`/ops` route): 7-day summary cards, Errors-only filter, click-to-inspect Span Waterfall bars, and Slowest Spans table.
- Expanded `SettingsDrawer` in `web/src/components/DatasetBrowser.tsx` with `highlightCitations` toggle and `savedViews` (pin current page, one-click jump, remove; persisted in `localStorage`).
- Added unit and live-DB smoke tests in `tests/test_web_ops.py` and rebuilt static frontend assets.
