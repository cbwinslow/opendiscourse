# District & Politician Scorecard Design Spec (Draft, 2026-12-28)

> **Status:** Design only — **no SQL views created yet.** Built from live verified schema inventory (`opendiscourse`, PostgreSQL 17, 749 GB).

## Guardrails (from `AGENTS.md`)

- **No opaque single score.** Every metric stands on its own with source, vintage, and reliability tier (`established`, `estimated`, `exploratory`).
- **No verdict labels** (never `"bribed"`, `"insider trading"`, `"lie"`). Show timelines and linked facts side by side.
- **No name-matching people.** Federal person joins use BioGuide (`core.person_identifier`); disclosures without official IDs stay `person_id = NULL` (`link_status = 'no_official_id'`).
- **No averaging medians or percentages.** Counts sum; medians/rates/MOEs must be recomputed from numerator + denominator counts or read directly at the target layer.

## 1. Geographic Layer Spine (Verified Live)

| Layer (`geography_type`) | `core.geography` | With Polygon (`core.geography_boundary`) | Vintage Range | Rollup Role |
|---|---:|---:|---|---|
| `block_group` | 245,465 | 242,747 | 2020 | Smallest ACS area layer |
| `tract` | 86,413 | 85,528 | 2020 | Links to CDs via 2020 Decennial level `511` weights |
| `zcta` | 33,995 | 33,995 | 2016–2025 | Approximate centroid anchor only (never political key) |
| `place` | 32,659 | 32,188 | 2020 | Municipalities |
| `sldl` | 4,879 | 4,879 | 2024 | State House districts |
| `county` | 12,966 | 3,244 | 2016–2025 | Core economic/fiscal/health join spine |
| `puma` | 2,487 | 2,487 | 2020 | Microdata (PUMS) area |
| `sldu` | 1,964 | 1,964 | 2024 | State Senate districts |
| `cbsa` | 1,011 | 1,011 | 2016–2025 | Metro / micropolitan areas |
| `congressional_district` | 670 | 670 | 1789–2024 | Primary federal policy & spending unit |
| `state` | 1,772 | 56 | 2016–2025 | States + DC + territories |
| `county_subdivision` | 38,001 | **0 (gap)** | — | Needs TIGER polygon load |
| `school_district_combined` | 12,819 | **0 (gap)** | — | Needs TIGER polygon load |
| `urban_area` | 2,645 | **0 (gap)** | — | Needs TIGER polygon load |
| `aiannh` | 704 | **0 (gap)** | — | Needs TIGER polygon load |
| `vtd` (voting district) | **missing** | **0 (gap)** | — | Unlocked by `decennial_pl` (2020) + TIGER VTD |

## 2. Proposed District Profile Grain (`district_geoid × year / congress`)

| Domain | Source Table(s) Live | Metric Examples | Tier |
|---|---|---|---|
| Demographics | `fact.acs_area_value`, `fact.decennial_value` | Total population, voting-age pop, age/race/education counts, poverty ratio (recomputed) | `established` (decennial) / `estimated` (ACS w/ MOE) |
| Housing | `fact.ahs_record`, `fact.building_permit`, ACS housing | Total units, owner vs renter counts, vacancy rate, annual building permits | `estimated` |
| Economy & Tax | `fact.business_pattern`, `fact.irs_soi_district_value`, `fact.county_migration` | Establishments, payroll, AGI distribution brackets, net migration | `established` |
| Federal Money | `fact.award_district_total`, `fact.federal_award_year_*` | Total obligations & grants/contracts by agency & year | `established` |
| Health & Environment | `fact.cdc_places_estimate`, `fact.epa_tri_facility_geography`, `fact.epa_sdwa_violation` | Chronic-disease prevalence, TRI releases (99.998% geo-linked), drinking-water violations | `estimated` / `established` |
| Voting Context | `fact.cvap_estimate`, `fact.cps_voting_person`, `fact.election_survey_answer`, `fact.election_vote` | Citizen voting-age population, registration/turnout survey rates, election returns | `estimated` / `exploratory` |

## 3. Proposed Politician Evidence Profile Grain (`person_id × congress`)

| Domain | Source Table(s) Live | Evidence Shown Side-by-Side | Tier |
|---|---|---|---|
| Identity & Committees | `core.person`, `mart_member_current_committees` | BioGuide ID, chamber, state/district, committee assignments | `established` |
| Voting Record | `fact.member_vote`, `mart_member_vote_history` | Roll-call votes linked to bills, party alignment, missed votes | `established` |
| Legislation | `core.bill`, `core.bill_sponsorship`, `core.bill_cbo_cost_estimate` | Sponsored/cosponsored bills, subjects, CBO cost estimates | `established` |
| Disclosures & Trades | `mart_house_disclosure_filings`, `fact.senate_trade` | Filing dates, transaction dates, asset descriptions (Senate `person_id` gated) | `established` (raw) / `exploratory` (links) |
| Lobbying & Influence | `mart_lobbying_filings`, `fact.doj_fara_*` | Lobbying filings, FARA registrants (ZIP5 centroid anchor only) | `established` |
| Institutional Record | `fact.member_misconduct`, `fact.member_misconduct_consequence` | GovTrack misconduct cases & dated consequences (515/515 linked) | `established` |
| District Context | District Profile above | What their constituents' district looks like during the same congress | `estimated` |

## 4. Confirmed Next Data Loads Before Building Views

1. **`decennial_pl` (2020 redistricting file)** — voting-district demographics (`census-voting-districts-add-up`).
2. **TIGER polygons** for `county_subdivision`, `school_district_combined`, `urban_area`, `aiannh`, and `vtd` (2020).
3. **Precinct-level general election returns** (e.g., Harvard Dataverse / MIT Election Lab) to join with `vtd`.
4. **`core.amendment_action`, `amendment_cosponsor`, `amendment_text`** (currently 0 rows).
