# Goal-Seek Prompt (v7): Senate LDA Lobbying, IRS Form 990 NGOs, USAspending Grants & Unified Entity Resolution

Use this prompt with `/goal docs/GOAL-SEEK-PROMPT.md` to run the next autonomous build-test-review loop.

---

```text
GOAL: Launch the Accountability & Money-Flow Wave (Option 1) while strengthening OpenDiscourse's
centralized identity graph (people + organizations by official IDs) and bill-detail depth inside
`opendiscourse` (`core`/`fact`/`mart`) with 100% provenance, zero silent data loss, zero
name-matching, and full portability for any citizen checkout:
  1. Phase 7A — Senate LDA Federal Lobbying Trial Connector (`senate.lda_lobbying`):
     - Probe official `https://lda.senate.gov/api/v1/filings/` (public REST API, zero auth or free
       key) to confirm HTTP 200, JSON schema, pagination, and rate limits.
     - Register `senate_lda` / `senate.lda_lobbying` in `inventory/sources.yaml` + field checklist
       `inventory/fields/senate.lda_lobbying.yaml`.
     - Build thin HTTP adapter `providers/senate_lda.py` and portable 10-stage Connector
       `ingestion/senate_lda.py` (`research-db load-senate-lda --year 2025 --limit 200`), retaining
       raw JSON in `DATA_ROOT` with SHA-256 checksum and persisting filings into `core.document`
       (`document_type='senate_lda_filing'`) plus canonical registrant/client organizations into
       `core.organization` + `core.organization_identifier` (`namespace='senate_lda_registrant'` /
       `'senate_lda_client'`). Never name-match lobbyists to `core.person`.
     - Build & test `mart.mart_lobbying_filings` (timeline-only view/table exposing registrant,
       client, income/expenses, filing year/period, issue codes, and specific bill references
       lobbied — `reliability_tier='established'`, `metric_version='v1'`, zero verdict labels).
  2. Phase 7B — IRS Form 990 Nonprofits / NGOs Trial Connector (`irs.form_990_nonprofits`):
     - Probe official public nonprofit API / IRS 990 index (e.g., ProPublica Nonprofit Explorer
       public JSON API `https://projects.propublica.org/nonprofits/api/v2/search.json` or official
       IRS 990 TEOS index CSV `https://apps.irs.gov/pub/epostcard/990/xml/{year}/index_{year}.csv`
       — zero auth, official EIN-keyed records!).
     - Register `irs_990` / `irs.form_990_nonprofits` in `inventory/sources.yaml` + field checklist
       `inventory/fields/irs.form_990_nonprofits.yaml`.
     - Build thin HTTP adapter `providers/irs_990.py` and bounded portable 10-stage Connector
       `ingestion/irs_990.py` (`research-db load-irs-990 --year 2025 --limit 500`) retaining raw
       index/JSON in `DATA_ROOT` and upserting NGOs strictly by **EIN** into `core.organization` +
       `core.organization_identifier (namespace='ein')` plus filing records into `core.document`
       (`document_type='irs_form_990'`). Never name-match NGO officers to `core.person`.
     - Build & test `mart.mart_nonprofit_organizations` (EIN-keyed NGO registry with filing counts,
       form types 990/990EZ/990PF, and official IRS XML URLs — ready to bridge to USAspending
       federal grants by EIN!).
  3. Phase 7C — USAspending.gov Federal Grants & Contracts Pilot (`usaspending.awards`):
     - Probe official public zero-auth `https://api.usaspending.gov/api/v2/search/spending_by_award/`
       to confirm HTTP 200, fields (recipient name, UEI/EIN when available, Congressional district,
       awarding agency, award amount, CFDA/description).
     - Build bounded portable Connector (`providers/usaspending.py`, `ingestion/usaspending.py`,
       `research-db load-usaspending --fiscal-year 2025 --limit 200`) retaining raw JSON in
       `DATA_ROOT` and persisting awards into `core.document` (`document_type='usaspending_award'`)
       + `mart.mart_federal_awards_by_district` joining directly to Congressional districts.
  4. Phase 7D — Centralized Entity Graph, Bill Clauses & Investigative Research Portal Blueprint:
     - Register **CourtListener / RECAP (`courtlistener.cases` — federal & state court dockets/opinions)**
       and **GovInfo Congressional Record / Committee Hearings (`govinfo.congressional_record`,
       `govinfo.hearings`)** on `inventory/dataset-roadmap.yaml` so every planned entity-profile
       domain (bills, votes, amendments, memberships, NGO affiliations, donations, STOCK Act trades,
       lobbying, federal grants, court cases, floor speeches, and hearing witnesses) is tracked.
     - Write a concrete, reusable architecture blueprint
       (`docs/research/2026-12-18-entity-graph-and-bill-clauses.md`) specifying:
       (a) how `core.person` + `core.person_identifier` and `core.organization` +
       `core.organization_identifier` power a unified entity-linked research website (query any
       person or organization and return bills, votes, amendments, memberships, NGO ties,
       donations, disclosures, lobbying, grants, and court cases with direct primary-source links);
       (b) how GovInfo BILLS XML full text parses into `core.document_chunk` for clause-level
       search and deterministic/exploratory entity tagging;
       (c) how the decoupled pipeline (`download -> inventory -> ingest -> dbt mart -> read-only
       API/export`) stays 100% portable and reusable for any citizen checkout.

ALREADY COMPLETED & LIVE ON PORT 5434 (PRs #158-#186 — do NOT redo):
- Federal Congress 106-119 normalized, linked, classified (`vote_kind` v1), social handle history
  (R24), 0 stuck runs (R11), active daily timer `od-refresh-congress.timer` (05:15 UTC, 2 GB/day
  operator-approved, `SuccessExitStatus=2`).
- Federal Executives: 80/80 U.S. Presidents & VPs (131 terms, 0 conflicts).
- All **56 / 56** U.S. states, territories, and DC promoted live for **13 / 13 OpenStates tables**
  (0 person conflicts, 100% roll-call parity, +7,634 legislative posts, +901,585 bill documents,
  ~47.21M member votes, ~1.69M bills, ~14.14M bill actions, ~8.72M sponsorships, ~31,707 people).
- Portable monthly `research-db refresh-openstates` + disabled monthly timer templates.
- Multi-cycle FEC (`2018`–`2026`, 5 cycles, $12.91B, 925 BioGuide-linked members), multi-year House
  Clerk Financial Disclosures (`2020`–`2025`, 16,060 filings / 3,463 STOCK Act PTRs), NYC City Council
  pilot (200 bills / 121 local laws), and all dbt marts live & tested.

NON-NEGOTIABLE RULES:
1. Read `AGENTS.md`, `docs/PROJECT-STATE.md`, and `inventory/dataset-roadmap.yaml` before coding.
2. Never name-match people (official IDs only: BioGuide, FEC, OCD, LIS, ICPSR, GovTrack) and never
   name-match organizations where an official ID exists (EIN, UEI, Senate LDA registrant/client ID).
3. Never overwrite or delete retained source files in `DATA_ROOT`.
4. Keep `opendiscourse` (`core`/`fact`) as master; zero machine-specific paths anywhere.
5. No market-price data, no news product, NEVER opaque single scores or verdict labels.
6. Every Alembic migration (if any — prefer existing `core.organization`, `core.organization_identifier`,
   `core.document`, `core.bill_document` first!) MUST be adoption-safe and pass
   `scripts/render_baseline_ddl.py --check`.
7. Keep all live pilot downloads strictly bounded (< 50 MB each); stop and ask operator before any
   multi-GB bulk download.

MANDATORY REVIEW & VERIFICATION LOOP (every PR):
1. Tests first (unit + DB tests with mocked HTTP covering happy path, failure, idempotency,
   provenance, and zero person name-matching).
2. Run `just check-fast`, affected DB tests WITHOUT `-n`, and `dbt test` on all new/changed marts.
3. Update `inventory/dataset-roadmap.yaml` status (`planned` -> `partial`/`loaded` for piloted
   sources) and `docs/PROJECT-STATE.md`, squash-merge on green CI, and leave `main` checked out.
```
