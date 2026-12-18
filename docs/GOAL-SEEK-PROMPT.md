# Goal-Seek Prompt (v6): 13/13 OpenStates Tables, Monthly Refresh Workflow, Portability Audit & Future Roadmap

Use this prompt with `/goal docs/GOAL-SEEK-PROMPT.md` to run the next autonomous build-test-review loop.

---

```text
GOAL: Harden OpenDiscourse into a completely self-contained, 100%-complete, portable, and
reusable U.S. public-policy research platform before opening the next wave of external domains
(NGOs, lobbying, federal grants):
  1. Phase 6A — Complete 13 / 13 OpenStates tables: extend `openstates_promote.py` to also promote
     `opencivicdata_division`, `opencivicdata_post`, and `opencivicdata_billdocument` into
     `core.division`, `core.post`, `core.document`, and `core.bill_document` using fast Postgres
     `COPY` temp tables, test idempotency, and backfill all 56/56 U.S. jurisdictions live.
  2. Phase 6B — Monthly OpenStates Refresh Workflow & Overnight `bill_text` Partial Diagnosis:
     - Inspect why `od-refresh-congress.service`'s first overnight run exited 2 (`bill_text`
       returned `partial`) and fix or cleanly document expected partial-run handling.
     - Build a portable, decoupled `ingestion/refresh_openstates.py` (`research-db refresh-openstates`
       with `--dry-run`, `--month`, `--skip-download`, `--skip-restore`, `--limit`) tying together:
       resolve latest monthly `.pgdump` -> capacity preview -> download into `DATA_ROOT` ->
       optional restore into separate read-only `openstates` DB -> 133-column `check_openstates_fdw_drift`
       -> idempotent `promote-openstates --all-states` -> dbt mart refresh. Ship opt-in disabled
       systemd monthly timer templates (`scripts/ops/od-refresh-openstates.{service,timer}`).
  3. Phase 6C — Citizen Portability Verification & Future Dataset Roadmap:
     - Verify a fresh database bootstrap (`alembic upgrade head`, `sync_inventory`,
       `validate_inventory`, `validate_contracts`, `validate_person_joins`,
       `scripts/render_baseline_ddl.py --check`) and audit `src/` for any accidental
       machine-specific paths.
     - Record high-value next-wave datasets cleanly in `inventory/dataset-roadmap.yaml` (and
       `inventory/sources.yaml` as planned/gated, without writing ingestion code yet):
       - **IRS Form 990 (Nonprofits / NGOs by EIN, Schedule I grants, Schedule C lobbying)**
       - **Senate LDA (Federal Lobbying Disclosure Act API — bill lobbying & spending)**
       - **USAspending.gov (Federal Grants & Contracts by recipient EIN & Congressional district)**

ALREADY COMPLETED & LIVE ON PORT 5434 (PRs #158-#182 — do NOT redo):
- Federal Congress 106-119 normalized, linked, classified (`vote_kind` v1), social handle history
  (R24), 0 stuck runs (R11), active daily timer `od-refresh-congress.timer` (05:15 UTC, 2 GB/day
  operator-approved).
- Federal Executives: 80/80 U.S. Presidents & VPs (131 terms, 0 conflicts) in `mart_executive_terms`.
- All **56 / 56** U.S. states, territories, and DC promoted live for 10/13 OpenStates tables with
  0 person conflicts & 100% roll-call parity (`COPY` bulk inserts): ~47.21M member votes, ~1.69M
  bills, ~14.14M bill actions, ~8.72M sponsorships, ~1.22M roll calls, ~31,707 people.
- Multi-cycle FEC (`2018`–`2026`, 5 cycles, $12.91B, 925 BioGuide-linked members), multi-year House
  Clerk Financial Disclosures (`2020`–`2025`, 16,060 filings / 3,463 STOCK Act PTRs, never
  name-matched), NYC City Council pilot (200 bills / 121 local laws), and all dbt marts live & tested:
  `mart_member_overview` (12,798), `mart_bill_overview`, `mart_member_voting_profile`,
  `mart_member_legislative_profile`, `mart_member_current_committees`, `mart_member_campaign_finance`,
  `mart_house_disclosure_filings`, `mart_state_member_voting_profile` (60,620),
  `mart_governor_bill_actions` (415,676), `mart_district_legislative_context` (13,860).

NON-NEGOTIABLE RULES:
1. Read `AGENTS.md`, `docs/PROJECT-STATE.md`, and `inventory/fields/openstates.dump.yaml` first.
2. Never name-match people (official IDs only: BioGuide, FEC, OCD, EIN for organizations/NGOs).
3. Never overwrite or delete retained source files in `DATA_ROOT`.
4. Keep `opendiscourse` (`core`/`fact`) as master; NEVER write to the read-only `openstates`
   database from promotion code (only an explicit operator-run restore step refreshes `openstates`).
5. Every Alembic migration MUST be adoption-safe (`IF NOT EXISTS` / `IF EXISTS`) and pass
   `scripts/render_baseline_ddl.py --check`.
6. Do NOT enable `od-refresh-openstates.timer` without explicit operator approval of its monthly
   download budget (~4-8 GB/month compressed `.pgdump`). Keep the template disabled by default.
7. Do NOT get sidetracked into building NGO/lobbying connectors in this loop — only register them
   cleanly on the roadmap after Phases 6A and 6B are verified and merged.

EXECUTION QUEUE (one cohesive PR per item, squash-merge on green CI, leave `main` checked out):
1. Phase 6A — Complete 13 / 13 OpenStates Tables (`division`, `post`, `billdocument`):
   - Inspect `core.division`, `core.post`, `core.document`, and `core.bill_document` schemas on
     port 5434 so every column, unique constraint, and foreign key matches cleanly.
   - Extend `ingestion/openstates_promote.py` to promote `opencivicdata_division`,
     `opencivicdata_post`, and `opencivicdata_billdocument` using chunked FDW lookups and Postgres
     `COPY` temp tables + `ON CONFLICT DO NOTHING / DO UPDATE`.
   - Extend `tests/test_openstates_promote.py` to assert all 13 tables promote and rerun with 0
     duplicates; run `just check-fast` + `uv run pytest tests/test_openstates_promote.py`.
   - Open PR, squash-merge on green CI, then backfill the 3 new tables across all 56/56 states
     live (note: verify runtime & disk space; consider a `--tables` or fast path so we don't
     unnecessarily re-read 47M `personvote` rows during the 3-table backfill!).
2. Phase 6B — Overnight `bill_text` Diagnosis + Portable `refresh-openstates` Workflow:
   - Diagnose `bill_text` exit-code-2 / `partial` status from the Dec 17 05:15 UTC systemd run;
     fix root cause or configure `SuccessExitStatus=2` / clear reporting if partial is expected
     upstream behavior.
   - Build `ingestion/refresh_openstates.py` + CLI `research-db refresh-openstates` (`--dry-run`,
     `--month`, `--skip-download`, `--skip-restore`, `--limit`) + unit tests + disabled systemd
     monthly timer templates (`scripts/ops/od-refresh-openstates.{service,timer}`).
   - Verify `--dry-run` live, run `just check-fast` + unit tests, open PR, squash-merge on green CI.
3. Phase 6C — Portability Audit & Next-Wave Dataset Roadmap (NGOs / Lobbying / Grants):
   - Audit `src/` for any hardcoded machine-specific paths (e.g. `/mnt/`, `/home/`), verify clean
     fresh-DB bootstrap & inventory/contract/person-join validators pass.
   - Add planned roadmap entries for **IRS Form 990 (NGOs / Nonprofits)**, **Senate LDA (Federal
     Lobbying)**, and **USAspending.gov (Federal Grants & Contracts)** to
     `inventory/dataset-roadmap.yaml` (and `inventory/sources.yaml` if appropriate without breaking
     `validate_inventory` / `test_identity_gate.py`).
   - Run `just check-fast` + `tests/test_inventory_valid.py` + `tests/test_identity_gate.py`,
     update `docs/PROJECT-STATE.md`, open PR, squash-merge on green CI, leave `main` checked out.

MANDATORY REVIEW & VERIFICATION LOOP (every PR):
1. Tests first (unit + DB tests covering happy path, failure, idempotency, provenance).
2. Run `just check-fast`, affected DB tests WITHOUT `-n`, and `scripts/render_baseline_ddl.py --check`
   when schema changes.
3. Audit SQL plans and live row counts; confirm zero silent data loss and zero machine-specific paths.
4. Update `docs/PROJECT-STATE.md`, squash-merge on green CI, and leave `main` checked out.
```
