# Goal-Seek Prompt (v5): Complete All 56 U.S. States, Multi-Cycle FEC & Disclosures, and Unified Politician Profiles

Use this prompt with `/goal docs/GOAL-SEEK-PROMPT.md` to run the next autonomous build-test-review loop.

---

```text
GOAL: Complete nationwide 56/56 U.S. legislative coverage and multi-cycle cross-domain depth inside
`opendiscourse` (`core`/`fact`/`mart`) with 100% provenance, zero silent data loss, zero
name-matching, and full portability for any citizen checkout:
  1. Load multi-cycle FEC campaign finance summaries (2018, 2020, 2022, and 2026 if published —
     ~1.5 MB/cycle straight from fec.gov) and rebuild `mart.mart_member_campaign_finance`.
  2. Load multi-year U.S. House Clerk Financial Disclosure XML indexes (2020–2024 — ~100 KB/year,
     zero auth, zero name-matching) and verify `mart.mart_house_disclosure_filings`.
  3. Promote ALL remaining 30 U.S. states/territories from local `openstates_source` FDW in clean
     resumable batches (`--all-states --skip-existing --limit 10`), verify 100% roll-call parity
     and 0 person conflicts on every state, and rebuild `mart.mart_state_member_voting_profile` and
     `mart.mart_governor_bill_actions` across all 56/56 U.S. jurisdictions!
  4. Build a unified, evidence-backed federal politician profile dbt mart (`mart.mart_member_overview`
     combining voting attendance/party agreement, sponsored/enacted laws, current committees,
     executive terms, and multi-cycle FEC campaign finance — strictly BioGuide-joined, versioned,
     with explicit reliability tiers and ZERO opaque single scores or verdict labels).
  5. Build Work Order #5 foundation: a `mart.mart_bill_overview` dbt view exposing bill identity,
     official title, CRS/NYC plain-language summaries (where present), sponsor/cosponsor counts,
     enacted public-law / local-law status, and linked roll-call counts across federal, state, and
     local layers.

ALREADY COMPLETED & LIVE ON PORT 5434 (PRs #158-#178 — do NOT redo):
- Federal Congress 106-119 normalized, linked (19,696 roll calls -> bills incl. 2,988 Senate
  amendments), classified (100% vote_kind v1), social handle history (R24), 0 stuck runs (R11),
  portable `refresh-congress` + active daily systemd timer `od-refresh-congress.timer` (05:15 UTC,
  2 GB/day operator-approved), 0 open Dependabot alerts.
- Federal Executives: 80/80 U.S. Presidents & Vice Presidents (131 terms, 0 conflicts) linked to
  Congressional history in `mart.mart_executive_terms`.
- 26/56 U.S. states/territories/DC promoted live with 0 conflicts & 100% roll-call parity under
  globally unique `ocd-vote` keys (393,059 bills, 3,087,704 bill actions, 3,488,731 sponsorships,
  217,196 roll calls, 14,413,278 member votes, 20,866 people).
- Local Government Pilot: zero-auth NYC City Council Legislation Connector (`local.nyc_council`,
  200 recent bills / 121 enacted local laws live).
- Phase 5A FEC 2024 cycle live (41,730 rows staged; `mart_member_campaign_finance`: 565 rows,
  557 BioGuide-linked members, $2.684B receipts, $458.09M PACs).
- Phase 5B House Clerk 2025 FD live (2,977 filings incl. 515 STOCK Act PTRs;
  `mart_house_disclosure_filings`, never name-matched).
- Phase 5D District Context live (`mart_district_legislative_context`: 13,860 rows across 126
  districts and 110 Census ACS metrics).

NON-NEGOTIABLE RULES:
1. Read `AGENTS.md` and `docs/PROJECT-STATE.md` before starting.
2. Never name-match people (official IDs only: BioGuide, FEC candidate ID, OCD, LIS, ICPSR, GovTrack).
3. Never overwrite or delete retained source files in `DATA_ROOT`.
4. Keep `opendiscourse` (`core`/`fact`) as master; NEVER write to the read-only `openstates` database.
5. No market-price data, no news product, NEVER an opaque single score, and NEVER verdict labels
   ("bribed", "insider trading", "lie"): every derived mart carries `metric_version`, reliability
   tier (`established`, `estimated`, `exploratory`), explicit denominators, and drill-down keys.
6. Every Alembic migration MUST be adoption-safe (`IF NOT EXISTS` / `IF EXISTS`) and pass
   `scripts/render_baseline_ddl.py --check`.
7. Stop and ask operator approval before: downloading multi-GB FEC itemized individual-contribution
   (`indiv`) files, opening Congress 120 (starts 2027-01-03), or exceeding the 2 GB/day budget.

EXECUTION QUEUE (one cohesive PR per code change, squash-merge on green CI, leave `main` checked out):
1. Multi-Cycle FEC Summaries (2018, 2020, 2022, + 2026 if live HTTP 200):
   - Check HTTP 200 on `2018`, `2020`, `2022`, and `2026` FEC `cn/cm/ccl/webl` archives (~1.5 MB each).
   - Run `uv run research-db load-fec-summary --cycle <YYYY>` for each available cycle.
   - Rebuild & test `mart.mart_member_campaign_finance` via `dbt run` + `dbt test` and verify
     multi-cycle member coverage.
2. Multi-Year House Clerk Financial Disclosures (2020–2024):
   - Run `uv run research-db load-house-fd --year <YYYY>` for 2020, 2021, 2022, 2023, 2024
     (~100 KB/year, zero auth, zero name-matching).
   - Verify `mart.mart_house_disclosure_filings` totals by year and filing type (PTRs, Annual, etc.).
3. Complete All Remaining 30 U.S. States Promotion (26/56 -> 56/56):
   - Run `uv run research-db promote-openstates --all-states --skip-existing --limit 10` in batches
     until `promoted_count == 0` (56/56 U.S. states, territories, and DC promoted!).
   - Verify 0 person conflicts and 100% roll-call parity (`roll_calls_upserted == roll_calls_total`)
     on every newly promoted state; monitor disk space (`df -h`) between batches.
   - Rebuild & test `mart.mart_state_member_voting_profile` and `mart.mart_governor_bill_actions`
     across all 56 jurisdictions.
4. Unified Evidence-Backed Profile & Bill Overview dbt Marts (PR):
   - Add `dbt/models/marts/mart_member_overview.sql` (table, grain `person_id`): combines BioGuide,
     full name, career Congressional voting totals & attendance (`mart_member_voting_profile`),
     career sponsored/enacted laws (`mart_member_legislative_profile`), current committee count
     (`mart_member_current_committees`), executive terms count (`mart_executive_terms`), and
     multi-cycle FEC fundraising totals (`mart_member_campaign_finance`) — zero opaque scores,
     explicit `reliability_tier = 'established'` and `metric_version = 'v1'`.
   - Add `dbt/models/marts/mart_bill_overview.sql` (view, grain `bill_id`): exposes bill identity
     across all layers (federal, state, local), title, introduced/latest action dates, enacted law
     count (`core.bill_law` + NYC `law_number`), sponsor/cosponsor counts (`core.bill_sponsorship`),
     linked roll-call count (`core.roll_call`), and plain-language summary text where present in
     `metadata` — `metric_version = 'v1'`.
   - Add dbt schema tests in `dbt/models/marts/_marts.yml`, run `dbt run` + `dbt test` live, run
     `just check-fast`, open PR, squash-merge on green CI.
5. Final Audit & Project State Sync:
   - Verify all 56/56 U.S. jurisdictions, multi-cycle FEC, multi-year House disclosures, and all
     dbt marts live on port 5434.
   - Update `docs/PROJECT-STATE.md` with exact verified counts, merge to `main`, verify clean
     `git status` on `main` and green `just check-fast`.

MANDATORY REVIEW & VERIFICATION LOOP (every PR):
1. Tests first (unit + DB tests + dbt tests).
2. Run `just check-fast`, affected DB tests WITHOUT `-n`, and `dbt test` on all new/changed marts.
3. Audit SQL plans, disk space, and live row counts; confirm zero silent data loss and zero
   machine-specific paths.
4. Update `docs/PROJECT-STATE.md`, squash-merge on green CI, and leave `main` checked out.
```
