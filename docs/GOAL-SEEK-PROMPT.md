# Goal-Seek Prompt (v8): Entity Evidence Marts, Bill-Clause Chunks, Court/Hearing/Record Connectors

Run the next autonomous build-test-review loop with either:
- Antigravity: `/goal docs/GOAL-SEEK-PROMPT.md`
- Claude Code: `/loop Read docs/GOAL-SEEK-PROMPT.md and execute the next unfinished phase end to end (see "Claude Code loop contract").` (no interval = self-paced)

## Claude Code loop contract

Each iteration: (1) read this file, AGENTS.md, docs/PROJECT-STATE.md; (2) pick the first phase not
marked done in PROJECT-STATE; (3) build it test-first, run the verification loop, open a PR and
squash-merge on green CI; (4) record the phase in PROJECT-STATE.md (that file is the loop's memory,
because each iteration starts without chat history); (5) stop and ask the operator before any
multi-GB download, new key/paid tier, schema migration that is not adoption-safe, or an identity join
that would need name matching; (6) when 8A-8D are all merged and recorded, output
`<!-- GOAL_COMPLETE -->` and do not schedule another iteration.
v7 (Phases 7A-7D, PRs #189-#192: Senate LDA, IRS 990, USAspending, entity-graph blueprint) is complete.
Design source: `docs/research/2026-12-18-entity-graph-and-bill-clauses.md` (sections 3-6).

---

```text
GOAL: Turn the loaded money/lobbying/NGO/awards/vote data into the entity-linked research layer the
blueprint describes, then widen coverage, with 100% provenance, zero name-matching, zero silent
data loss, and full portability:
  1. Phase 8A - Entity evidence marts (no new download): build and dbt-test
     `mart.mart_person_evidence` and `mart.mart_organization_evidence` as unions over existing
     domains (bills/sponsorships, votes, committees, campaign finance, House disclosures; lobbying,
     Form 990, USAspending awards, memberships) in the common shape: person_id/organization_id,
     domain, source_record_id, occurred_at, title, role, amount, canonical_url, source_artifact_id,
     reliability_tier, metric_version. Resolve entities ONLY via core.person_identifier /
     core.organization_identifier; person-keyed rows go through identitygate. Add a read-only
     entity lookup (`research-db entity-profile --person bioguide:ID | --org ein:ID`) returning
     entity, identifiers, evidence[] by date, and coverage_notes[] for unloaded domains.
  2. Phase 8B - BILLS XML clause chunker: `research-db chunk-bills` reads retained GovInfo BILLS XML
     (via bill_text_source_record / ingest.current_artifact) and writes deterministic
     core.document_chunk rows (section/clause-first, 1,200-token budget, stable ordinals, SHA-256,
     structural path + char offsets in metadata). Idempotent, resumable, bounded by --limit/--congress.
     Add a read-only full-text search path (mart or query SQL); an index migration only if
     adoption-safe and render_baseline_ddl.py --check passes. Deterministic tags only
     (reliability_tier='established'); exploratory tagging stays out of core.
  3. Phase 8C - New source connectors, one bounded pilot each, each preceded by a written contract
     (coverage, licence, size) and capacity preview; change roadmap gate only in the story that
     opens the source: `govinfo.congressional_record`, `govinfo.hearings` (BioGuide-keyed, gated by
     person_join), `courtlistener.cases` (check API auth/terms first; stop and ask the operator if a
     key or paid tier is required). Then add their evidence unions to the two entity marts.
  4. Phase 8D - Read-only export/API surface over the allowlisted marts (exports.py pattern), no
     arbitrary SQL, with docs for a citizen checkout (download -> inventory -> ingest -> mart -> export).

ALREADY COMPLETED & LIVE (do NOT redo): everything in v7 plus Phases 1-7D: Congress 106-119, executives,
56/56 OpenStates jurisdictions (13/13 tables), FEC 2018-2026, House FD 2020-2025, NYC Council pilot,
Senate LDA, IRS 990, USAspending, marts, daily refresh timer.

NON-NEGOTIABLE RULES: (same as v7) read AGENTS.md + docs/PROJECT-STATE.md + inventory/dataset-roadmap.yaml
first; official IDs only, never name-match; never overwrite/delete retained files; no machine-specific
paths; no market prices/news product/opaque scores/verdict labels; migrations adoption-safe; pilots
< 50 MB, ask before any multi-GB download; operator replies in plain language with options and a
recommendation.

VERIFICATION LOOP (every PR): tests first (happy, failure, idempotency, provenance, no name-matching);
`just check-fast`; affected DB tests without -n; `dbt test` on changed marts; update roadmap + PROJECT-STATE;
squash-merge on green CI; leave main checked out.
```
