# Goal-Seek Prompt (v9): reusable build-research-review-docs loop

This is the standing loop. Phase lists change; the loop contract below does not. v8 (Phases 8A-8D) is
complete except the CourtListener token gate; v9 phases are listed at the bottom.

Run with Claude Code: `/loop Read docs/GOAL-SEEK-PROMPT.md and execute the next unfinished phase (see "Loop contract").`
(no interval = self-paced). Antigravity output is unverified: re-run gates and get independent review.

## Loop contract (every iteration, in order)

1. **Orient.** Read this file, AGENTS.md, `docs/PROJECT-STATE.md` (the loop's memory). Check `git branch --show-current`,
   `git status`, `git worktree list`, open PRs and `list_sessions`; if another session edits the same folder or files,
   work in `git worktree add -b <branch> ../od-wt-<name> origin/main` and never touch its files.
2. **Research.** Before writing code: search for a maintained project (`reuse.md`), read the relevant ADR, skill
   (`.agents/skills/opendiscourse-*`) and contract in `inventory/`; probe the real endpoint or database read-only;
   check library docs (context7) rather than memory. Record unverified facts as unverified.
3. **Build test-first.** Failure, idempotency, resume and provenance cases included. Portable paths only; no `/mnt`,
   no drive letters, no bash-only logic in Python, no `fcntl`/POSIX-only imports without a fallback.
4. **Verify.** `just check-fast`; affected DB tests without `-n`; `dbt test` on changed marts;
   `uv run python scripts/render_baseline_ddl.py --check` after any schema change; `research-db schema-audit` after index or table changes.
5. **Review.** Run an independent review of your own diff (`code-review`, `pr-gatekeeper`, or `silent-failure-hunter`
   for error handling); fix real findings, record skipped ones with reasons.
6. **Docs sweep.** Update everything the change touches: PROJECT-STATE entry, `inventory/dataset-roadmap.yaml`,
   `.env.example`, `docs/citizen-checkout.md`, README, skill files, `stories.yaml`; grep the old names so nothing
   stale remains.
7. **Record.** Before merging, write what was done, what is open and the next phase into PROJECT-STATE and commit it
   on the PR branch, so a clean checkout of `main` carries the handoff.
8. **Ship and loop.** Small commits, PR, squash-merge on green CI (standing instruction), leave the main checkout on
   `main`; remove your worktree and branch when merged; delete only scratch files you created, never retained
   artifacts. Stop and ask the operator only as `AGENTS.md` "Operating mode" says (licensed or non-government sources, data-use agreements, over 100 GB, below the free-space floor, new key or paid tier, non-adoption-safe migration); never for a name-matching join (forbidden).
   When no phase remains output `<!-- GOAL_COMPLETE -->` and schedule nothing.

Tools to use: `research-db run-report`, `schema-audit`, `datasets --universe`, `entity-profile`; the postgres, context7,
codebase-memory and serena MCP servers; subagents (`postgres-pro`, `database-optimizer`, `code-reviewer`).

Operator replies: plain answer first, terms explained, options with a recommendation, what happens next.

## Phases v10 (supersede v9 order; read `docs/MASTER-PLAN.md`)

Execute waves, not stories: Wave 0 foundations (command center, charters, cold tier, bootstrap profiles), then Waves 1-8 in
the Master Plan. Each loop iteration finishes a whole wave step (all sources in it), not one table.

## Phases v9 (kept)

Operator direction in PROJECT-STATE (district chain first) takes precedence over this order; otherwise first
unfinished wins.

- 9A Portability: done 2026-12-18 (legacy paths, `rate_gate`). CI fast lane on Windows and macOS done (PR #214). Open: PowerShell or Python
  equivalents of `bootstrap_upstream.sh` and the ops scripts, DB tests off Linux, citizen-checkout dry run on a clean machine.
- 9B Index and schema audit: tool done; the two big unused ACS/CBP indexes reviewed and kept (2026-12-19). Open: the
  un-indexed foreign keys (most are provenance columns) if a real query needs one; adoption-safe migrations only.
- 9C Docs and contracts tightening after PROJECT-STATE settles (it is very long; split history into an archive file).
- 9D Optional Parquet/DuckDB export beside `research-db export` (analytics extra already exists).
- 9E District chain: Stories 10.4-10.6 are merged; continue from the loop memory in `docs/PROJECT-STATE.md`.

---

## v8 reference (kept for history)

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
