# Session handoff: Congress 120 readiness (2026-10-01)

## Start here

Read, in order:

1. `AGENTS.md`
2. `docs/PROJECT-STATE.md`
3. `_bmad-output/implementation-artifacts/spec-congress-120-readiness.md`

## Scope and safety boundary

This is the approved **Congress 120 readiness without early acquisition** work.
It makes Congress 120 an explicit future target without starting data work.

- Do not download, stage, load, publish, or schedule Congress 120 data unless
  the operator later gives explicit approval after official sources publish it.
- Do not change the active ACS/AHS service.
- Do not start FEC or financial-disclosure work.
- Preserve existing user/concurrent edits; the workspace was intentionally
  dirty when this work began.

## Work completed

- `src/opendiscourse_research/coverage.py`
  - Congress 120 is an explicitly supported selection.
  - The default coverage range remains Congresses 108–119.
- `src/opendiscourse_research/ingestion/house_votes.py` and
  `senate_votes.py`
  - Explicit Congress 120 selection is accepted.
  - No-option runs remain restricted to Congresses 108–119.
- `src/opendiscourse_research/cli.py`
  - Relevant command bounds allow 120; coverage help says its default remains
    108–119.
- `src/opendiscourse_research/providers/congress.py`
  - The catalogue includes 120 as a future candidate.
- `inventory/contracts/congressional_refresh.yaml`
  - Added disabled `congress120wip`.
  - It requires an official GovInfo manifest, capacity preview, and operator
    approval before any acquisition.
- Tests updated for the supported range.

## Verification evidence

- Passed before the last interruption:

  ```sh
  uv run pytest tests/test_sync_votes_cli.py tests/test_bill_text_unit.py tests/test_coverage.py -q
  ```

- `just check-fast` was started. Ruff passed. Its pytest output reached the
  final displayed progress group with no shown failure, but the final summary
  was not captured. Re-run it before declaring the work complete.

## Remaining work

1. Re-run `just check-fast` and retain its final result.
2. Review the full diff against baseline commit
   `8d711522479bf8818ea7f808519eb3a98aadcfc7`.
3. Update `docs/PROJECT-STATE.md` with the Congress-120 readiness decision and
   the deferred Census-2026 congressional-boundary decision. Do not overwrite
   concurrent edits.
4. Complete the BMAD review workflow for
   `_bmad-output/implementation-artifacts/spec-congress-120-readiness.md`.
5. Do not mark the work complete until checks pass and the diff is reviewed.

## Important design decision

Census 2026 congressional boundaries remain a separate WIP decision. The
existing TIGER loader handles 2016–2025 shapefile packages and does not model
congressional districts. Do not treat the Congress-120 code readiness change
as approval to ingest those boundaries.
