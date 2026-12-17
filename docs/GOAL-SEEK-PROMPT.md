# Goal-Seek Prompt (v4): FEC Campaign Finance, STOCK Act Trial, Remaining 40 States & Cross-Domain Joins

Use this prompt with `/goal docs/GOAL-SEEK-PROMPT.md` to run the next autonomous build-test-review loop.

---

```text
GOAL: Advance OpenDiscourse from a verified 3-layer legislative warehouse (Federal + 16 States + NYC)
into a complete 50-state + cross-domain U.S. public-policy research warehouse inside `opendiscourse`
(`core`/`fact`/`mart`) with 100% provenance, zero silent data loss, zero name-matching, and full
portability for any citizen checkout:
  1. Phase 5A (Work Order #3): FEC Campaign Finance — complete the reviewed BioGuide <-> FEC
     candidate-committee join contract, load small FEC master/linkage/summary files (cn, cm, ccl,
     webl/webk) via `fec_bulk.py` after a capacity preview, and build `mart.mart_member_campaign_finance`
     (strictly identifier-joined via the 1,533 existing `namespace='fec'` IDs in `core.person_identifier`).
  2. Phase 5B (Work Order #4): STOCK Act Disclosures & Trades (small trial first) — write a source
     contract (official House Clerk FD/PTR XML index, license, size, coverage), build a bounded
     trial Connector into `DATA_ROOT` + `core`/`fact`, and expose a timeline-only dbt mart (zero
     verdict labels, zero market-price feeds).
  3. Phase 5C: Remaining 40 U.S. States Promotion — promote the remaining 40 U.S. states/territories
     from local `openstates_source` FDW in clean resumable batches (`--all-states --skip-existing
     --limit 10`), verify 100% roll-call parity (`ocd-vote/...` key), and refresh
     `mart.mart_state_member_voting_profile` and `mart.mart_governor_bill_actions`.
  4. Phase 5D: Cross-Domain Economic & Housing Joins (FRED + Census/ACS/AHS) — audit existing
     `fact.measurement` series and `core.geography_crosswalk`, and build a district-linked dbt mart
     joining legislative representation/enacted bills to district housing & economic indicators.

ALREADY COMPLETED & LIVE ON PORT 5434 (PRs #158-#174 — do NOT redo):
- Federal Congress 106-119 normalized, linked (19,696 roll calls -> bills incl. 2,988 Senate
  amendments), classified (100% vote_kind v1), social handle history (R24), 0 stuck runs (R11),
  portable `refresh-congress` + active daily systemd timer `od-refresh-congress.timer` (05:15 UTC,
  2 GB/day operator-approved), 0 open Dependabot alerts.
- Federal Executives (PR #166, #170): 80/80 U.S. Presidents & Vice Presidents (131 terms, 0
  conflicts) linked to Congressional voting/sponsorship history in `mart.mart_executive_terms`.
- Federal profile dbt marts live & tested: `mart_member_voting_profile` (6,608 rows),
  `mart_member_vote_history`, `mart_member_legislative_profile` (7,713 rows),
  `mart_member_current_committees` (3,919 seats).
- OpenStates 133-column FDW drift gate (PR #165) + fast chunked state promotion with bill actions,
  sponsorships, batch mode, and globally unique `ocd-vote` roll-call keys (PR #167, #169, #174):
  16/56 U.S. states/territories live (DE, AK, VI, GU, AS, MP, WY, ND, SD, NV, ID, CO, KS, VT, UT,
  AR — 272,474 total bills, 2,111,766 bill actions, 2,979,601 sponsorships, 146,699 roll calls,
  10,963,891 member votes, 0 person conflicts).
- State & Governor dbt marts live & tested: `mart_state_member_voting_profile` (11,109 rows across
  2,286 legislators in 12 states), `mart_governor_bill_actions` (59,063 actions across 33,296 bills
  in 13 jurisdictions).
- Local Government Pilot (PR #171): zero-auth NYC Open Data City Council Legislation Connector
  (`local.nyc_council`, `research-db load-local-nyc`, 200 recent bills / 121 enacted local laws live).

NON-NEGOTIABLE RULES:
1. Read `AGENTS.md`, `docs/PROJECT-STATE.md`, and `inventory/contracts/fecbulk.yaml` before coding.
2. Never name-match people (official IDs only: BioGuide, FEC candidate ID, OCD, LIS, ICPSR, GovTrack).
   Call `identitygate.require_person_join` before promoting person-keyed campaign finance/disclosure rows.
3. Never overwrite or delete retained source files in `DATA_ROOT`.
4. Keep `opendiscourse` (`core`/`fact`) as master; NEVER write to the read-only `openstates` database.
5. No market-price data, no news product, and NEVER verdict labels ("bribed", "insider trading", "lie"):
   every derived mart carries `metric_version`, reliability tier, explicit denominators, and timelines.
6. Every Alembic migration MUST be adoption-safe (`IF NOT EXISTS` / `IF EXISTS`) and pass
   `scripts/render_baseline_ddl.py --check`.
7. Stop and ask operator approval before: downloading multi-GB FEC itemized individual-contribution
   (`indiv`) files, opening Congress 120 (starts 2027-01-03), or exceeding the 2 GB/day budget.
   (Small FEC master/summary files < 50 MB and local `openstates_source` FDW promotion require zero
   bulk transfer.)

EXECUTION QUEUE (one cohesive PR per item, squash-merge on green CI, leave `main` checked out):
1. Phase 5A — FEC Campaign Finance (Master, Linkage & Candidate Summary):
   - Inspect `inventory/contracts/fecbulk.yaml`, `src/opendiscourse_research/ingestion/fec_bulk.py`,
     and `inventory/sources.yaml` (`fec.campaign_finance` `person_join` block).
   - Write/finalize the reviewed BioGuide <-> FEC candidate join contract (`docs/contracts/` or
     `inventory/contracts/fecbulk.yaml`) proving how `core.person_identifier (namespace='fec')`
     (1,533 members) joins to FEC `cn` (candidate master), `ccl` (candidate-committee linkage), and
     `webl` (House/Senate current campaign financial summary — tiny < 5 MB per cycle!).
   - Run capacity preview + load one recent cycle (2024) of `cn`, `cm`, `ccl`, and `webl` through
     portable Connectors / `fec_bulk.py` with retained raw zips in `DATA_ROOT`, full field-completeness
     checklist, and unit + DB tests (idempotency, failure, provenance, zero name-matching).
   - Build and test `mart.mart_member_campaign_finance` (per member x cycle receipts, disbursements,
     cash-on-hand, individual/PAC totals, `reliability_tier = 'established'`, `metric_version = 'v1'`).
2. Phase 5C (Batch 1 of Remaining States) — Promote Next 10 U.S. States & Refresh State Marts:
   - Run `research-db promote-openstates --all-states --skip-existing --limit 10` live on port 5434.
   - Verify 0 person conflicts and 100% roll-call parity (`loaded_roll_calls == source_votes` for each
     newly promoted state).
   - Rebuild and test `mart.mart_state_member_voting_profile` and `mart.mart_governor_bill_actions`.
3. Phase 5B — STOCK Act Financial Disclosures & Trades (Small Trial):
   - Probe official U.S. House Clerk Financial Disclosure XML index (`disclosures-clerk.house.gov`,
     e.g., 2024/2025 FD XML index — tiny, public, zero auth) to confirm HTTP 200, schema, and size.
   - Write source contract + field checklist (`inventory/fields/disclosures.house_fd.yaml`), build a
     bounded trial Connector (e.g., 2025 Periodic Transaction Report index rows -> `DATA_ROOT` +
     `core`/`fact` with strict official-ID join / explicit unlinked count, never name-matching),
     with unit + DB tests and a timeline-only dbt view.
4. Phase 5D — Cross-Domain District Context Mart (Census/ACS/AHS + FRED):
   - Audit existing `fact.measurement`, `core.geography_crosswalk`, and `ingestion/fred.py` live on
     port 5434.
   - Build a documented, tested dbt mart (`mart.mart_district_legislative_context`) linking
     Congressional/state districts to available housing, demographic, and economic indicators.

MANDATORY REVIEW & VERIFICATION LOOP (every PR):
1. Tests first (unit + DB tests covering happy path, failure, idempotency, resume, provenance).
2. Run `just check-fast`, affected DB tests WITHOUT `-n`, `dbt test` for any new/changed marts,
   and `scripts/render_baseline_ddl.py --check` whenever schema changes.
3. Audit SQL plans (avoid slow OR nested loops or multi-way FDW scans), check for silent data loss,
   and confirm zero machine-specific paths.
4. Update `docs/PROJECT-STATE.md`, squash-merge on green CI, and leave `main` checked out.
```
