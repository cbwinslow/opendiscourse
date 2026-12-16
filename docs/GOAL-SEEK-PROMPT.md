# Goal-Seek Prompt (v3): All-States Promotion, Governor Actions, Local Open-Data Pilot & Cross-Domain Marts

Use this prompt with `/goal docs/GOAL-SEEK-PROMPT.md` to continue the autonomous build-test-review loop.

---

```text
GOAL: Complete the multi-layer U.S. public-policy warehouse inside opendiscourse (core/fact/mart)
with 100% provenance, zero silent data loss, zero name-matching, and full portability for any
citizen checkout:
  1. Complete State Legislatures promotion (all 56 states/territories, including bill actions,
     Governor signings/vetoes, and bill sponsorships) + state politician voting profile dbt marts.
  2. Add Governor terms/vetoes summary marts and a verified public Local Government open-data
     pilot (Council Data Project / public Socrata city council portal — NOT unauthenticated
     Legistar, which returned HTTP 403).
  3. Advance Federal freshness (R6/R9/R8 when approved) and Cross-Domain joins (FEC, disclosures,
     Census/ACS/AHS, FRED, crime).

ALREADY COMPLETED & LIVE ON PORT 5434 (PRs #158-#167 — do NOT redo):
- Federal Congress 106-119 normalized, linked (19,696 roll calls -> bills incl. 2,988 Senate
  amendments), classified (100% vote_kind v1), social handle history (R24), 0 stuck runs (R11),
  portable refresh-congress + opt-in systemd templates (R6), 0 open Dependabot alerts.
- Federal profile dbt marts live & tested: mart_member_voting_profile (6,608 rows),
  mart_member_vote_history, mart_member_legislative_profile (7,713 rows),
  mart_member_current_committees (3,919 seats).
- Federal Executives (PR #166): 79/80 U.S. Presidents & Vice Presidents + 130 terms live from
  executive.yaml (1 upstream conflict B001005 safely logged in ingest.identity_conflict).
- OpenStates 133-column FDW drift gate (PR #165) + State Promotion Pipeline & live Delaware pilot
  (PR #167): 14 sessions, 48 orgs, 142 legislators, 5,467 bills, 8,561 roll calls, 190,910 member
  votes (97.65% OCD-linked, 4,591 NULL voter_id counted, 100% idempotent on rerun).

NON-NEGOTIABLE RULES:
1. Read AGENTS.md, docs/PROJECT-STATE.md, and docs/research/2026-12-16-all-layers-source-contracts.md.
2. Never name-match people (official IDs only: BioGuide, OCD, LIS, ICPSR, GovTrack, verified bridges).
3. Never overwrite or delete retained source files in DATA_ROOT.
4. Keep opendiscourse (core/fact) as master; NEVER write to the read-only openstates database.
5. Every migration MUST be adoption-safe (IF NOT EXISTS / IF EXISTS) and pass
   `scripts/render_baseline_ddl.py --check`.
6. Stop and ask operator approval before: enabling unattended download timers (needs byte limit),
   opening Congress 120 (starts 2027-01-03), or starting any new multi-GB bulk network transfer
   without a capacity preview. (Reading the local read-only openstates_source FDW requires zero
   network downloads.)

EXECUTION QUEUE (one cohesive PR per item, squash-merge on green CI, leave main checked out):
1. Phase 3B — Enrich OpenStates Promotion with Bill Actions (incl. Governor Signings/Vetoes) &
   Bill Sponsorships + Resumable Multi-State Batch Mode:
   - Extend `ingestion/openstates_promote.py` to also promote `opencivicdata_billaction` ->
     `core.bill_action` (preserving Governor signed/vetoed/override actions!) and
     `opencivicdata_billsponsorship` -> `core.bill_sponsorship` (OCD person_id only; count
     unlinked sponsorships without guessing).
   - Add `--all-states` (or repeatable `--jurisdiction`) resumable per-state commit mode with
     clear per-state progress reporting and fail-closed drift gate (`check_openstates_fdw_drift`).
   - Add DB tests proving action/sponsorship promotion, idempotency, and zero name-matching.
   - Re-run Delaware live to verify actions + sponsorships, then promote the next bounded batch
     of states (or all remaining states with clean progress checkpoints and disk-space monitoring).
2. Phase 3C — Multi-Jurisdiction Politician & Governor Action dbt Marts:
   - Add `mart.mart_state_member_voting_profile` (attendance & vote counts for promoted state
     legislators, drilling down to `core.roll_call` and `core.bill`).
   - Add `mart.mart_governor_bill_actions` (extracting Governor signings, vetoes, and overrides
     from promoted state `core.bill_action` rows with full bill & state provenance).
   - Run `dbt run` and `dbt test` live on port 5434.
3. Phase 4B — Local Government Open-Data Pilot (Zero-Auth Public Portal):
   - Identify and verify one public, unauthenticated municipal council open-data source (e.g.,
     Council Data Project public API / NYC Open Data Socrata legislation dataset) with a written
     source contract (URL, license, size, identifiers).
   - Build a portable, bounded pilot Connector into `core`/`fact` with unit + DB tests.
4. Phase 4C — Resolve Upstream Conflict Review & Executive Profile Mart:
   - Audit the single `B001005` (Aaron Burr) `multiple_owners` conflict in `ingest.identity_conflict`
     and document the exact root cause for operator review (never auto-merge without evidence).
   - Add `mart.mart_executive_terms` summarizing U.S. Presidents and Vice Presidents linked to
     their Congressional voting/legislative history where BioGuide overlaps.
5. Operator-Gated Items (pause and report exact previews if not yet approved):
   - R6/R9: Run `research-db refresh-congress --congress 119` and enable daily timer once 2 GB
     daily limit is explicitly approved.
   - R8: Open Congress 120 once GovInfo publishes its manifest and operator approves.

MANDATORY REVIEW & VERIFICATION LOOP (every PR):
1. Tests first (unit + DB tests covering happy path, failure, idempotency, resume, provenance).
2. Run `just check-fast`, affected DB tests WITHOUT `-n`, and `scripts/render_baseline_ddl.py --check`
   when schema changes.
3. Audit SQL plans (avoid slow OR nested loops), check for silent data loss, and confirm zero
   machine-specific paths.
4. Update `docs/PROJECT-STATE.md`, squash-merge on green CI, and leave `main` checked out.
```
