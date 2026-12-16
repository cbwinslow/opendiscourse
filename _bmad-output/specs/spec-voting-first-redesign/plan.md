# Voting repair: implementation plan

Spec: `SPEC.md` (this folder) (approved by the operator 2026-11-27).
Execution: one agent, in order, test first, one commit per task, PR, merge on green CI.

## Global constraints

- Alembic for schema; runtime SQL in `sql/query/`; bound parameters.
- Links come from official identifiers only (Congress, bill type, number). Never names or titles.
- A loader never deletes or overwrites a retained file.
- Gates: `just check-fast`; affected DB tests without `-n`; full suite in CI.

## Review focus

- A refreshed roll call whose official bill number changed keeps a stale link.
- A bill loaded after its roll call stays unlinked.
- A procedural label (JOURNAL, ADJOURN, MOTION, QUORUM) or another Congress's bill gets linked.
- An index build blocks writes on a live table.
- A failed backup mirror destroys the previous good copy.

## Batch 1

- [x] T1 (R12): `tests/conftest.py` gives database tests their own 300 s timeout.
      Proof: `tests/test_artifact_versioning.py` passes with no `--timeout` flag.
- [x] T2 (R1): `sql/query/votes/link_house_roll_call_bills.sql`, `link_house_bills()`,
      House `_finish`, `research-db link-vote-bills` (no network), upsert clears a link when
      the official number changes. Tests in `tests/test_house_votes_connector.py`.
- [x] T3 (R4): revision adds `member_vote_person_idx` and `roll_call_bill_idx` concurrently;
      same indexes in `models/core.py`. Check `scripts/render_baseline_ddl.py --check`.
- [x] T4 (R13): backup script keeps a second copy in `OPENDISCOURSE_BACKUP_MIRROR_DIR`.
      Operator decision: the server is the backup location.
- [x] T5: apply to the live warehouse (backup first), measure, record in `PROJECT-STATE.md`.

## Later batches (plan each when reached)

2. **Federal voting accuracy & completeness (active, 2026-12-16):**
   - [x] R2: Senate amendment parent-bill links (2,988 bill-backed amendments linked; 14 `Treaty Doc.` left unlinked).
   - [x] R3: Versioned `vote_kind` classification (`passage`, `amendment`, `procedural`, `nomination`, `treaty`, `election`, `other`).
   - [ ] R5: Record decision on the 2 remaining tally mismatches (`roll_call_count_disagreements.sql`).
   - [ ] R0: End-to-end voting-path review.
   - [x] R24: Preserve social-account handle history and retired accounts; handle unlisted social networks as partial instead of aborting member loads.
3. **Federal freshness, portability & Congress 120:**
   - [x] R7, R22, R23: `load-legislators` and `sync-committee-membership` acquire latest upstream files directly.
   - [x] R11: Clean up the 7 stuck `running` rows in `ingest.run` and attribute voting runs.
   - [x] R6 + R9: Single portable `refresh-congress` command (`research-db refresh-congress` + opt-in systemd templates); 119th refresh & timer await operator-approved download limit.
   - [ ] R8: Open Congress 120 (starts 2027-01-03) with manifest, capacity preview, and operator approval.
   - [ ] R10: Profile and speed up `research-db coverage`.
4. **Profiles and static pages (Phase 2):**
   - [x] dbt `mart` models live (`mart_member_voting_profile`: 6,608 profiles across 1,451 members, Congresses 108–119; `mart_member_vote_history` drill-down view; 5/5 dbt tests passing).
   - [ ] Optional static HTML profile pages (awaiting operator format confirmation).
5. **All-layers expansion (Phases 3–5, operator mandate 2026-12-16):**
   - State legislatures: complete OpenStates read-only audit (Issue #100) and promote into `core`/`fact` (Issues #101–#102) — keep `opendiscourse` as master, never write into the `openstates` dump.
   - Executives & local governments: add `executive.yaml` (Presidents/VPs), then write verified source contracts and connectors for Governors (terms + OpenStates veto actions + verified executive-order source) and Local Governments (Granicus Legistar API / Council Data Project).
   - Cross-domain joins: Campaign finance (FEC), STOCK Act disclosures, Census/ACS/AHS housing, FRED, and FBI crime data onto the verified `core.person` and `core.division` backbone.
6. **Tidy-up:** R14–R18. R14: tools in use are Antigravity/Gemini, Claude, Codex, OpenCode; confirm from each tool's documentation which folders it reads before removing any.
