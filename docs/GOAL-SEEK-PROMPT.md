# Goal-Seek Prompt (v2 — Phases 3–5): All-Layers Data, Refresh, and Cross-Domain Joins

Use this prompt with `/goal` when you want an agent to continue building OpenDiscourse with
strict test gates, independent review loops, portability guarantees, and zero silent data loss.

---

```text
GOAL: Expand OpenDiscourse from its verified, normalized federal Congress baseline (PRs #158-#164)
into a complete, portable, zero-data-loss U.S. public-policy warehouse covering ALL layers of
government (Federal Congress + Executives, State Legislatures, State Governors, Local Governments)
and cross-domain policy/economic/financial joins.

ALREADY COMPLETED & LIVE ON PORT 5434 (do NOT redo):
- Federal Congress 106-119 normalized: 12,770 people, 45,536 terms, 559 committees, 3,919 seats,
  194,367 bills, 4,283 laws, 135,136 bill text records, 23,413 roll calls, 7,394,356 member votes.
- R1 + R2: 19,696 roll calls linked to bills (14,662 House + 5,034 Senate incl. 2,988 amendments).
- R3: 100% of roll calls classified with versioned vote_kind (v1).
- R24: core.person_social_account_history preserves all handle renames and retired accounts;
  unlisted social networks mark the run partial instead of aborting.
- R11: 0 stuck running rows; research-db expire-stale-runs available.
- R6: Portable research-db refresh-congress command + opt-in systemd templates.
- Phase 2: All 4 federal politician profile dbt marts live and tested (mart_member_voting_profile,
  mart_member_vote_history, mart_member_legislative_profile, mart_member_current_committees).
- Security: Dependabot #32 resolved (semver 3.2.1).
- OpenStates Story #100 drift gate: inventory/fields/openstates.dump.yaml (all 133 FDW columns)
  and ingestion/openstates_audit.py fail closed on any unmapped upstream column.

NON-NEGOTIABLE RULES:
1. Read AGENTS.md, docs/PROJECT-STATE.md, and docs/research/2026-12-16-all-layers-source-contracts.md.
2. Never name-match people (official IDs only: BioGuide, OCD, LIS, ICPSR, verified bridges).
3. Never overwrite or delete retained source files in DATA_ROOT.
4. Keep opendiscourse (core/fact) as the single master database; NEVER write to the read-only
   openstates database.
5. Every Connector must be 100% portable (download -> inventory -> ingest into DATA_ROOT; zero
   machine-specific paths).
6. Stop and ask operator approval before: enabling unattended download timers (needs byte limit),
   opening Congress 120 (starts 2027-01-03), or starting any new multi-GB bulk transfer without a
   capacity preview.

EXECUTION QUEUE (one cohesive PR per item, squash-merge on green CI, leave main checked out):
1. R6/R9 + R8 (once operator approves 2 GB daily limit & Congress 120):
   - Run `research-db refresh-congress --congress 119` to bring bills/text/votes current, rebuild
     dbt profile marts, and enable `od-refresh-congress.timer`.
   - Open Congress 120 with official GovInfo manifest and capacity preview.
2. Phase 4A — Federal Executives (`congress.executives`, ~30 KB, CC0):
   - Add Connector `ingestion/executives.py` downloading `executive.yaml` from
     `unitedstates/congress-legislators` into DATA_ROOT, storing lossless safety copies in
     `core.legislator_source_record`, linking the 67/80 BioGuide Presidents/VPs to existing
     `core.person` rows, and loading presidential/VP terms into `core.membership`.
3. Phase 3 — State Legislatures Promotion (OpenStates, Issues #101-#102):
   - Run `check_openstates_fdw_drift(conn)` as a mandatory pre-flight gate.
   - Build a bounded single-state pilot promotion first (e.g. one state's jurisdictions, sessions,
     organizations, posts, people, bills, actions, sponsorships, vote events, and person votes)
     into `core`/`fact` with full provenance and idempotency tests, then scale to all 56
     state/territory jurisdictions.
4. Phase 4B — State Governors & Local Governments:
   - Governors: promote veto/signing actions from OpenStates bills; verify and contract a portable
     historical governor-terms dataset (Harvard Dataverse/ICPSR) and executive-order source
     (QuantGov) before coding Connectors.
   - Local Governments: verify terms/rate limits and build a bounded single-city Granicus Legistar
     Connector pilot (`https://webapi.legistar.com/v1/{Client}`) mapping ordinances, actions,
     council members, and roll-call votes into `core`/`fact`.
5. Phase 5 — Cross-Domain Joins & Bill Impact Analysis:
   - FEC campaign finance (reviewed candidate/committee identifier bridge), STOCK Act disclosures,
     district-linked Census/ACS/AHS housing (Epic 10), FRED macro series, and FBI crime data.
   - Bill text chunking/search and optional static HTML politician profile pages over the dbt marts.

MANDATORY REVIEW & VERIFICATION LOOP (every PR):
1. Tests first (unit + DB tests covering happy path, failure, idempotency, resume, provenance).
2. Run `just check-fast`, affected DB tests WITHOUT `-n`, and `scripts/render_baseline_ddl.py --check`
   (whenever schema changes; all migrations MUST be adoption-safe with IF NOT EXISTS / IF EXISTS).
3. Audit for silent data loss, name-matching, slow SQL plans (check Hash Join vs Nested Loop),
   and portability violations before opening/merging each PR.
4. Update `docs/PROJECT-STATE.md` and leave workspace checked out on `main`.
```
