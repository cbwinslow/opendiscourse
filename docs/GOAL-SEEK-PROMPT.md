# Goal-Seek Prompt: OpenDiscourse Master Data & Verification Loop

Use this prompt with `/goal` when you want an agent to work thoroughly through the OpenDiscourse
data-pipeline backlog with mandatory testing, independent review loops, and zero silent data loss.

---

```text
GOAL: Make OpenDiscourse a rock-solid, portable, zero-data-loss U.S. public-policy research
warehouse (federal first, then state via OpenStates promotion, then executives/governors and
local governments) where every fact is normalized, linked by official identifiers, and traceable
to retained official source files.

BEFORE TOUCHING ANY CODE OR DATA:
1. Read AGENTS.md, docs/PROJECT-STATE.md, _bmad-output/specs/spec-voting-first-redesign/SPEC.md,
   and _bmad-output/specs/spec-voting-first-redesign/plan.md.
2. Follow the hierarchy of truth: current code+tests > migrations/schema > ADRs > active spec >
   GitHub > memory.
3. Obey all non-negotiable invariants:
   - Never name-match people (BioGuide / official IDs only).
   - Never overwrite or delete retained source artifacts in DATA_ROOT.
   - Never write to the read-only `openstates` database; promote from `openstates_source` into
     `opendiscourse` (`core`/`fact`).
   - Never ship machine-specific paths; every loader must run `download -> inventory -> ingest`
     into DATA_ROOT on any citizen's fresh checkout.
   - Never truncate or silently drop publisher fields: keep 100% lossless full-record safety
     copies alongside typed searchable columns, and record every field in `inventory/fields/`.
   - Stop and ask the operator before starting any new bulk download without a capacity preview,
     enabling unattended timers (needs approved byte limit), or opening Congress 120.

EXECUTION QUEUE (work in strict order, one cohesive PR per item, squash-merge on green CI,
and return the workspace checkout to `main` when done):
1. R3 (Vote Kind): Add versioned `vote_kind` classification (passage, amendment, procedural,
   nomination, treaty, election, other) from official question text; backfill live `core.roll_call`;
   report any unmatched text in `other`.
2. R24 (Social Handle History): Preserve historical social-media handles and retired accounts on
   `core.person_social_account` (do not overwrite or hard-delete history), and handle newly added
   unlisted social networks by keeping the full safety copy and marking the run partial instead of
   aborting the whole member load.
3. R11 (Stuck Runs & Attribution): Mark the 7 dead `running` rows in `ingest.run` failed with
   evidence and ensure voting loaders record targets cleanly.
4. R6 + R9 (Portable Refresh): Build `research-db refresh-congress` running legislators,
   committees, bills, bill text, votes, and bill-linking in dependency order, resumable and
   idempotent. Generate the exact capacity preview for refreshing 119th Congress bills/text/votes
   and for the unattended systemd timer, and present the size preview for operator approval.
5. R8 (Congress 120): Prepare the official manifest and capacity preview for Congress 120
   (starting 2027-01-03) and present for operator approval.
6. Phase 2 (Federal Voting Profiles): Build dbt `mart` models (attendance, party agreement,
   split-party agreement, legislation, current committees) with versioned definitions,
   denominators, and drill-through to official roll calls.
7. Phase 3 (State Legislatures — OpenStates Promotion, Issues #100–#102): Complete the read-only
   field disposition audit on `openstates_source`, then promote state jurisdictions, sessions,
   people, memberships, bills, and votes into `core`/`fact` with full provenance and portability.
8. Phase 4 (Executives & Local Governments): Add `executive.yaml` (Presidents/VPs), then write
   verified source contracts and Connectors for Governors (terms, OpenStates veto actions,
   verified executive-order sources) and Local Governments (Granicus Legistar API / Council Data
   Project).

MANDATORY REVIEW & VERIFICATION LOOP (repeat for EVERY PR):
1. Write tests FIRST (unit tests + DB tests covering happy path, failure, idempotency, resume,
   and provenance).
2. Run deterministic gates:
   - `just check-fast` (must exit 0)
   - Affected DB tests via `uv run pytest tests/<file>.py` WITHOUT `-n` (must exit 0)
   - If schema changed: `uv run python scripts/render_baseline_ddl.py --check` (must exit 0)
3. Run an independent review pass checking:
   - Any silent data loss, truncation, or unrecorded fields?
   - Any name-based joins, stale links on refresh, or machine-specific paths?
   - Any SQL injection risk (bound parameters only) or missing provenance columns?
   - Fix every material finding and re-run the full gate suite before opening/merging the PR.
4. Apply approved changes to the live warehouse (`postgresql:///opendiscourse?port=5434`), verify
   exact live row counts and zero regressions, and update `docs/PROJECT-STATE.md` and
   `_bmad-output/specs/spec-voting-first-redesign/plan.md`.

REPORTING STYLE:
Follow the operator reply rules in AGENTS.md: plain answer first, explain technical terms the first
time, give options with a recommendation whenever a decision is needed, never hide a risk or
failed check, and end with what happens next.
```
