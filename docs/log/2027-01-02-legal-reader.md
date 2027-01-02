# 2027-01-02 — Phase 3 Legal Document Reader (CLO-375)

- Enriched `src/opendiscourse_research/web/reader.py` with tooltip descriptions, labels, and official external links (`law.cornell.edu` for `U.S.C.`/`C.F.R.`, `congress.gov` for `Pub. L.`).
- Added `POST /api/reader/tokenize` in `src/opendiscourse_research/web/api.py` (read-only, bounded input).
- Added reusable Wikipedia-style `<LegalText />` component (`web/src/components/LegalText.tsx`) with color-coded citation highlighting and accessible hover/focus tooltip popups.
- Wired `<LegalText />` into `web/src/components/BillDossier.tsx` (`CRS Summary` and `Bill Clauses` excerpts) and rebuilt static assets.
- Extended `tests/test_web_reader.py` with tooltip/URL assertions and API endpoint tests.
