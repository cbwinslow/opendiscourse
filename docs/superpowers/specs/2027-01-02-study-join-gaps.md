# Study join gaps: plan and design (2027-01-02)

Status: slices 1–3 implemented; slices 4–5 tracked as blocked/backlog. No schema change is proposed yet.
Tracking: GitHub [#502](https://github.com/cbwinslow/opendiscourse/issues/502)–[#506](https://github.com/cbwinslow/opendiscourse/issues/506) and Linear `CLO-378`–`CLO-382` under programme #99 / `opendiscourse.com`.
Related: #104 (verified politician bridge), #105 (research marts), `docs/datasets/joins.md`, `docs/log/2027-01-01-study-join-marts.md`.

## Why this plan exists

The four study marts added in #494 work and pass their dbt tests, but the join audit left gaps that would otherwise be rediscovered by hand:

1. dbt model checks are not in CI, and `docs/mart.md` still describes the old all-views mart layer.
2. FEC election candidate lines carry official ids but are deliberately not joined to people while the `fec.election_results` gate is blocked; no reviewed contract exists yet.
3. `core.openstates_person_link` has 992 rows with no `person_id`; 161 can be filled by the existing `attach()` rule after people were promoted.
4. A government-finance study mart has no published total line loaded, and summing item rows would double count.
5. Organizations have one identifier namespace each and no free official EIN↔UEI bridge was found.

Each slice below states measured facts, the design chosen, alternatives rejected, and what "done" means. Numbers were measured on the live database on 2027-01-02.

## Slice 1: dbt CI guard and mart guide — #502 / CLO-378

### Measured facts

- `.github/workflows/test.yml` runs `fast`, `portable`, `portable-db`, `test` and `compressed`; none parses or tests the dbt project.
- `dbt/` is a standard dbt-core project (55 mart models, 6 staging models, both `_marts.yml` and `_staging.yml` match the SQL files one-for-one). `dbt parse` succeeds with a dummy profile and no database connection.
- Many marts are materialized as tables (29 explicit `table` configs, 16 views, 1 ephemeral); the project default is `view`. `research-db build-marts` runs `dbt run` then `dbt test`; `inventory/build.yaml` exposes it as the derived step `summaries`. `refresh-sources` does not rebuild marts.
- `docs/mart.md` still says every model is a view and there is no refresh step.

### Decision

- Add a non-DB test that parses every dbt YAML file, checks one-to-one model/YAML coverage, and checks every `ref()`/`source()` resolves.
- Add a small `dbt` CI job that installs the `marts` extra and runs `dbt parse` with no database connection. Model tests still require a populated database (`research-db build-marts`), and the docs say so.
- Rewrite `docs/mart.md` to describe the current materializations, the `build-marts` command, the `summaries` build step, and the fact that mart tests need loaded data.

### Rejected

- Running `dbt build`/`dbt test` in CI now: it needs a fully loaded warehouse and would be slow/flaky for a schema-only change; keep parse/consistency checks in CI, full tests locally and after loads.
- Only updating prose without a check: the stale guide happened because nothing failed when the project changed.

### Done means

CI fails on a broken dbt model, YAML file or dangling ref/source without loading data, and the mart guide describes tables and refresh accurately.

## Slice 2: FEC election-results person join contract — #503 / CLO-379

### Measured facts

- `fact.election_line` has 39,825 candidate lines; 34,498 carry `fec_ids` (19,315 distinct ids; 19,314 match the FEC candidate-id shape, one malformed id `H81D02064` on 2012 House line 1148, Simpson, Mike, matches no identifier).
- 14 candidate lines have a misprinted id kept only in `fec_id_printed` (13 printed-only, 1 also has a parsed id); misprinted ids are source evidence and are never corrected or matched.
- `core.person_identifier(namespace='fec')` has 1,740 ids for 1,534 people overall. In candidate lines, 1,513 distinct ids match, reaching 1,427 people and 7,307 lines.
- Of those people, 1,426 have a BioGuide id and cover 7,119 lines. One person (Donald Trump, 188 lines) has a FEC id but no BioGuide id.
- 37 candidate lines carry more than one printed id: 5 reach exactly one person (all BioGuide-identified), 32 reach no person; zero lines are ambiguous today.
- The `fec.election_results.person_join` gate is `blocked`, `via: fec`, `key: bioguide`. `identitygate.validate_person_joins` rejects an enabled non-stage contract for a blocked source.

### Decision

- Commit a pending-review contract `fecelections` (`inventory/contracts/fec_elections.yaml`): `enabled: false`, `approval: pending_review`, exact identifier routing only.
- Proposed rule: for each `fact.election_line` row with `kind = 'candidate'`, consider printed ids in `fec_ids` that match the FEC candidate-id shape; match exactly against `core.person_identifier(namespace='fec')`; attach `person_id`/`bioguide_id` only if all matched ids resolve to exactly one distinct person and that person holds a BioGuide id. Malformed ids, misprinted `fec_id_printed`, zero-person and multi-person lines stay unlinked and visible. No name matching, no fuzzy matching.
- Keep the inventory gate blocked until the operator approves the contract. Adding the pending contract must not change any mart output.
- Today the rule would link 7,119 lines to 1,426 people; 188 lines with the one non-BioGuide person, 32 multi-id lines with no match, 1 malformed-id line and the remaining unmatched lines stay unlinked.

### Alternatives rejected

- Joining candidates directly to `core.person` by FEC id without a contract: violates the gate and the operator's BioGuide rule.
- Joining on name or matching `first_name`/`last_name`: forbidden and error-prone.
- Treating `fec_id_printed` as an id: it is the publisher's misprint, evidence only.

### Done means

A reviewer can read one contract and say which lines would join, which are excluded and why; tests prove a pending contract cannot promote blocked rows; the gate stays blocked until operator approval.

## Slice 3: OpenStates relink after people are promoted — #504 / CLO-380

### Measured facts

- `core.openstates_person_link` has 46,026 rows; 45,034 have `person_id` (all match an `openstates`/`ocd` identifier owner) covering 20,436 distinct people; 992 have NULL `person_id`.
- Of the 992 NULLs: 161 choose an OpenStates id that now has a `core.person_identifier` owner under the existing `attach()` rule; 6 point only to `ocd-person/355be281-2f88-4108-b894-62c54b67fba3`, which is an undecided `ingest.identity_conflict` (`multiple_owners`); 831 have no owner (810 distinct printed ids; 809 have no jurisdiction on `core.openstates_person`, 2 are place-scoped, mostly local officials not promoted to `core.person`).
- Replaying `attach()` measured fills and zero clears: `openstates_person_link` +161, `openstates_membership` +275, `openstates_person_name` +33, `openstates_person_office` +5, `openstates_person_source` +288.
- `attach()` runs at the end of `load_people_records`; a standalone relink command was added in `feat/openstates-relink` after the first follow-up PR.

### Decision

- Added `research-db relink-openstates-people-records` (`openstates_records.relink_people_records`): it calls the existing `attach()` rule inside the same load and person-identity locks, snapshots before/after links in one transaction, and reports filled/cleared/reassigned counts per table. It is idempotent, traced, and creates no people.
- Tests use a cloned database for a person added later (fills all five record tables, second run changes nothing, CLI prints the report) and an undecided conflict (stays NULL).
- Ran the command on the live database on 2027-01-02: 161 links filled, zero cleared or reassigned, plus 275 membership, 33 person-name, 5 office and 288 source links filled. Live `core.openstates_person_link` is now 45,195 linked / 20,436 people / 831 NULL.
- Leave the 831 remaining rows NULL (6 touch the undecided `multiple_owners` conflict `ocd-person/355be281-2f88-4108-b894-62c54b67fba3`; all 831 have no current identifier owner). Open a product decision on whether local officials may be promoted to `core.person` from OpenStates ids alone; do not match names.
- Updated `docs/datasets/joins.md` and `docs/datasets/openstates.md`.

### Done means

Re-running relink links the 161 recoverable rows reproducibly and leaves unresolved rows visible as coverage limits. (Done in this slice.)

## Slice 4: Census government-finance totals — #505 / CLO-381

### Measured facts

- Census publishes annual summary workbooks `slsstab1` for 2017–2022; copies exist in the data lake (for example `22slsstab1.xlsx`, sheet `2022_US_WY`) with published lines such as line 1 `Revenue`, line 2 `General revenue` and line 54 `Expenditure`, by state and government level.
- `ingestion/government_finance.py` reads only fixed-width `.txt` individual-unit files. The summary workbooks are downloaded/retained but not parsed or loaded.
- Census directories `2024/` and `2023/` contain only the individual-unit zip, methodology PDF and response-rate workbook; no `slsstab1` summary workbook is published there yet.
- `fact.government_finance_total` for 2024 (`edition = ''`) has 22,810 rows and 216 item codes; six codes have no loaded title (`T18`, `X50`, `X62`, `X71`, `X80`, `Z01`), 2017–2024 `T18` appears, and 2017 changed the item-code scheme. `Z01` national 2024 value does not equal the 2022 published Revenue line. Never sum `fact.government_finance_item` to make a total, and filter `edition`.

### Decision

- Preferred: add a typed loader/contract for the official `slsstab1` workbooks for 2017–2022, preserving every published line, line number, label and source artifact, then build a study mart for those years only and label 2023–2024 as not yet published.
- A derivation from item definitions is allowed only if it reproduces every published `slsstab1` value for 2017–2022 exactly; otherwise keep the mart absent for those years.
- Keep `fact.government_finance_total` as the state-level totals source; do not sum item rows.

### Done means

A researcher can read published total and general revenue/expenditure by state and level with definitions and year coverage, or the repository records the exact missing 2023–2024 summary data and no undocumented total is exposed.

## Slice 5: Organization identifier bridge — #506 / CLO-382

### Measured facts

- `core.organization` has 1,975,952 rows. `core.organization_identifier` holds 916,393 `ein`, 910,651 `uei`, 130,669 `senate_lda_client`, 14,967 `senate_lda_registrant` and 3,272 `ocd` identifiers.
- Zero organizations hold identifiers from more than one namespace, so tax returns (EIN), awards (UEI), lobbying (LDA) and subnational bodies (OCD) do not join.
- GSA SAM.gov public Entity API data exposes UEI but treats TIN/EIN as Sensitive/CUI; no free public EIN↔UEI bridge was found there.
- FAC API returned `403 API_KEY_MISSING`; `https://www.fac.gov/data-download/` returned 404. Fields and terms for a free key are unverified.

### Decision

- Continue checking official dual-identifier sources (SAM public extract, FAC, USAspending recipient profiles, OMB single audit, IRS/OMB, Census governments) and record access/licence findings before writing any loader.
- If an official source exists, load a provenance-backed identifier map with ambiguous pairs visible and add a study-safe view/mart; if not, document the verified absence and keep the gap visible.

### Done means

Either a measured, provenance-backed cross-identifier map exists with official evidence, or the repository records the verified absence of a free official bridge and the exact blocked joins.

## Verification for this first PR (slices 1 and 2 plus docs)

- `uv run pytest -q tests/test_identity_gate.py tests/test_dbt_project.py tests/test_inventory_valid.py` (no DB).
- `DBT_ALLOW_EXPERIMENTAL_ADAPTERS=true uv run dbt parse --project-dir dbt --profiles-dir dbt --no-partial-parse` (no DB).
- `uv run ruff check src`.
- `uv run research-db build-marts --select mart_federal_election_results` after the changes to prove no output changed (requires the loaded database).
- Confirm the live gate stays blocked with `uv run research-db identity-status` (or `require_person_join`) and no mart SQL reads the pending contract.
