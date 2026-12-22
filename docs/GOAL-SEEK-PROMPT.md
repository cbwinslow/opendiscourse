# Goal-Seek Prompt (v8): Full-History Money & Influence (Wave 4), Organization Spine (Wave 3), Bill Clauses & Freshness

Use `/compact` first to save context tokens, then run `/goal docs/GOAL-SEEK-PROMPT.md` to execute the next coverage-first autonomous loop.

---

```text
GOAL: Execute the coverage-first expansion aligned with `docs/MASTER-PLAN.md` (Waves 3–4) so
OpenDiscourse holds maximum publisher history across money, lobbying, NGOs, and bill clauses,
fully linked through the centralized `core.person` and `core.organization` entity graph, with
zero stale command-center alerts and full citizen portability:
  1. Phase 8A — Refresh Stale Datasets & Full-History FEC Candidate/Committee Summaries (1980–2026):
     - Write charter `inventory/charters/fec.campaign_finance.yaml` (full cycles 1980–2026, size
       preview, licence, grain, keys).
     - Load ALL remaining available FEC even cycles (1980–2016 alongside 2018–2026) via
       `research-db load-fec-summary --cycle <YYYY>` (~1–2 MB/cycle, < 50 MB total) and rebuild
       & test `mart.mart_member_campaign_finance` and `mart.mart_member_overview`.
     - Refresh the stale economic/local datasets flagged by `research-db runs status`
       (`fred.series`, `treasury.yield_curve`, `bls.cpi`, `bls.laus`, `local.nyc_council`) so
       the command-center freshness board clears.
  2. Phase 8B — Unified Organization Spine Mart (`mart.mart_organization_overview`) + FEC `cm` /
     `pas2` PAC-to-Candidate Promotion:
     - Build `dbt/models/marts/mart_organization_overview.sql` (grain: `organization_id`) uniting
       every canonical organization across `core.organization_identifier` (`ocd`, `ein`, `uei`,
       `senate_lda_registrant`, `senate_lda_client`, `fec_cmte`) with linked IRS 990 filing
       counts, Senate LDA lobbying counts & totals, and USAspending award counts & totals — zero
       name-matching, zero verdict labels, explicit `reliability_tier` and `metric_version`.
     - Add portable network download + staging for FEC `pas2` (PAC-to-candidate transfers, ~15–29 MB
       per cycle, charter + capacity preview first) starting with recent cycles (2018–2026, ~120 MB
       total — well under the 100 GB/source standing approval) and expose `mart.mart_member_pac_transfers`
       joining `cand_id` strictly via `core.person_identifier (namespace='fec')`.
  3. Phase 8C — Full-Scale Streaming Connectors for IRS Form 990 (`COPY` bulk) & Senate LDA Bill
     Linking:
     - Write charters `inventory/charters/irs.form_990_nonprofits.yaml` and
       `inventory/charters/senate.lda_lobbying.yaml`.
     - Upgrade `ingestion/irs_990.py` to support full-year streaming via PostgreSQL `COPY` temp
       tables (`--all-rows` flag, resumable) so an entire IRS TEOS year (~93 MB CSV, ~500k NGO
       returns) loads in ~1–2 minutes instead of row-by-row inserts; load full 2025 index live and
       rebuild `mart.mart_nonprofit_organizations`.
     - Add deterministic bill-number extraction to `mart.mart_lobbying_filings` (linking explicit
       bill citations like `H.R. 1234` / `S. 567` in `lobbying_activities` to `core.bill` with
       `reliability_tier = 'estimated'`, never guessing ambiguous text).
  4. Phase 8D — GovInfo BILLS XML Clause Parser (`core.document_chunk`) & Deterministic Entity
     Extraction:
     - Implement the clause-level XML parser from
       `docs/research/2026-12-18-entity-graph-and-bill-clauses.md` (`ingestion/bill_clauses.py`,
       `research-db parse-bill-clauses --congress 119 --limit N`) parsing retained GovInfo BILLS
       XML files into `core.document_chunk` (exact `<title>` / `<section>` citations, 100%
       idempotent, zero network download) plus deterministic extraction of statutory citations
       (`U.S.C.`, `Public Law`) and dollar appropriations.
     - Run a verified live 119th Congress batch and expose `mart.mart_bill_clauses` + unit/DB tests.

ALREADY COMPLETED & LIVE ON PORT 5434 (through PR #239 — do NOT redo):
- Command center + SQL batch spans + daily `od-command-monitor.timer` (06:30 UTC) + daily
  `od-refresh-congress.timer` (05:15 UTC, 2 GB/day approved).
- Wave 1 TIGER 2020 small-area geography (`tract`, `block_group`, `puma`, `place`) loaded.
- Wave 2 GovInfo `CRPT`, `PLAW`, `CDOC` collections + historical bills/votes/hearings/debates
  built (do NOT touch files owned by active concurrent Wave 2 runs).
- All 56/56 U.S. states/territories/DC promoted live for all 13/13 OpenStates tables (~47.2M
  member votes, ~1.69M bills, ~14.1M actions, ~8.7M sponsorships, +7,634 posts, +901,585 bill
  documents) + portable `refresh-openstates`.
- Multi-cycle FEC (`2018`–`2026`, $12.91B, 925 members), House Clerk FD (`2020`–`2025`, 16,060
  filings / 3,463 PTRs), Senate LDA pilot (100 filings / 162 orgs), IRS 990 pilot (500 NGOs),
  USAspending pilot (200 awards), NYC City Council pilot (200 bills), and all dbt marts live.

NON-NEGOTIABLE RULES (per `AGENTS.md` + `docs/MASTER-PLAN.md`):
1. Read `AGENTS.md`, `docs/MASTER-PLAN.md`, and `docs/PROJECT-STATE.md` first.
2. **Plan the whole target first:** write `inventory/charters/<source>.yaml` (coverage, grain,
   keys, size preview, licence, refresh, verification) BEFORE writing code for any new/expanded source.
3. **Standing download approval:** Official U.S. government bulk files/APIs are pre-approved when
   capacity preview is recorded, size <= 100 GB per source, >= 300 GB free remains on `odspace`
   (currently ~1.3 TB free), licence is noted, and evidence is retained in `DATA_ROOT`. Stop and ask
   the operator for any non-government/licensed source, DUA, paid tier, or > 100 GB source.
4. Never name-match people or organizations where an official ID exists (BioGuide, FEC, OCD, EIN,
   UEI, LDA ID). Never overwrite/delete retained files in `DATA_ROOT`.
5. No market-price data, no news product, NEVER opaque single scores or verdict labels.
6. Every Alembic migration (prefer existing `core.*`/`stage.*` tables first!) MUST be adoption-safe
   and pass `scripts/render_baseline_ddl.py --check`.
7. One cohesive PR per phase, squash-merge on green CI, leave `main` checked out, and update
   `docs/PROJECT-STATE.md` with exact verified live counts.

MANDATORY REVIEW & VERIFICATION LOOP (every PR):
1. Tests first (unit + DB tests with mocked HTTP covering happy path, failure, idempotency,
   provenance, and zero person name-matching).
2. Run `just check-fast`, affected DB tests WITHOUT `-n`, and `dbt test` on all new/changed marts.
3. Audit SQL plans, disk headroom (`df -h`), and live row counts before merging.
4. Update `docs/PROJECT-STATE.md`, squash-merge on green CI, and leave `main` checked out.
```
