# Join map: keys, coverage and missing links

The warehouse joins on official numbers and boundaries, never on names. This page records the keys that are safe to use, the measured coverage, the study marts built on them (2027-01-01), and links that are still missing. Source-specific traps live in the other [dataset guides](README.md).

## Keys by subject

| Subject | Join on | Notes |
|---|---|---|
| People | `core.person_identifier` (`namespace`, `external_id`) to `person_id` | BioGuide for federal people; FEC, OpenStates and other namespaces are identifiers, not name matches. |
| Organizations | `core.organization_id`; `core.organization_identifier` (`namespace`, `external_id`) | Namespaces: `ein`, `uei`, `senate_lda_client`, `senate_lda_registrant`, `ocd`. They are not linked to each other. |
| Counties | `core.geography.geoid`, or the plain five-digit `county_geoid` / `state_fips || county_fips` | `core.geography` also stores other GEID formats; use the plain five-digit code for county panels. |
| Congressional districts | `district_geoid` **plus** `boundary_vintage` | District numbers are reused after redistricting. `boundary_vintage` picks the map. |
| School districts | Valid seven-digit `nces_id` = `school_district_geoid`; poverty join uses `state_fips || district_id` | The first two digits of a valid NCES id are the state FIPS code. |
| Federal elections | `(year, sheet, entry)` to votes; `district_geoid` + `district_boundary_vintage` to maps | `fec_ids` is printed data only; person linking stays gated until contract `fecelections` is approved. |
| Bills | `bill_id`, or `(congress, bill_type, bill_number)` | Official identifiers; never title matching. |

## Congressional district maps

**Use `core.geography.geoid` with the boundary vintage for the Congress:**

- **108th–118th (2003–2023):** odd first year of the Congress: 108 → 2003, 109 → 2005, 110 → 2007, 111 → 2009, 112 → 2011, 113 → 2013, 114 → 2015, 115 → 2017, 116 → 2019, 117 → 2021, 118 → 2023.
- **119th:** `boundary_vintage = 2024` (TIGER 2024), not 2025.
- **Historical coverage:** the UCLA/Lewis files hold 435 voting districts for the 108th–114th and 436 (adding DC) from the 115th. They do not hold the territorial delegates. The 2024 file has 444 rows: 435 voting districts, six delegate districts (DC and five territories) making 441 matchable districts, and three undefined `ZZ` rows.
- **Other marts:** `mart_district_metric_history` has vintages 2009, 2011, 2013, 2015, 2017, 2019, 2023 and 2024 (no 2021); it has 435/436 districts by vintage and 444 in 2024 (including the three `ZZ` rows). 264 of its 83,988 rows have no vintage (DC `1198` and PR `7298` in older releases). `mart_congressional_district_period` covers the 119th Congress only (441 districts). `core.division_boundary` also holds only the 119th.

## New study marts

All four are table marts with dbt tests. Amounts are in thousands of dollars unless the column ends in `_dollars`.

| Mart | Rows | Grain | Joins |
|---|---:|---|---|
| `mart_county_health_year` | 229,218 | county × data year × measure × value type | `county_geoid` + `data_year` to `core.geography` / `mart_county_year.year` |
| `mart_federal_election_results` | 54,561 | election year × sheet × candidate line × vote stage | `district_geoid` + `district_boundary_vintage`; `(year, sheet, entry)` to votes |
| `mart_congressional_district_income` | 2,616 | tax year × district | `district_geoid` + `district_boundary_vintage` |
| `mart_school_district_finance_year` | 487,470 | year × state × school system | `school_district_geoid` to `core.geography`; or finance/poverty within the row |

### County health (`mart_county_health_year`)

CDC PLACES 2025 release, county level only: 229,218 rows across 3,144 counties. Source county rows were 229,298; the 80 US-aggregate rows (`location_id = '59'`) are excluded. Data years are 2022 (5 measures, 31,440 rows) and 2023 (35 measures, 197,778 rows); the different measure sets mean an absent measure is not zero. Crude (`CrdPrv`) and age-adjusted (`AgeAdjPrv`) prevalence remain separate rows and must never be added together. 66 estimates are NULL where the publisher withheld them. All 6,101 distinct county-year pairs match `mart_county_year` on `county_geoid` and `year`.

### Federal elections (`mart_federal_election_results`)

Candidate lines only (`fact.election_line.kind = 'candidate'`), 39,825 lines across 2002–2024, expanded to 54,561 rows because a line can have several vote stages. Lines with no vote rows get `stage = 'not_reported'`: 1,641 rows, including 1,261 of the 1,684 lines in 2024 (House and Senate ballot lines without vote totals). There are 19 stages including `not_reported` and 461 distinct `district_geoid` values across all years; all are in `core.geography`.

- **Boundary matching:** 108th–114th matches 435 of 435 voting districts; 115th–118th matches 436 (voting plus DC); 119th matches all 441 (voting, DC and five territories). Earlier territorial delegates have no historical boundary row.
- **Party names:** `party_name` joins the 2024 state list or the same-year national list (`state = ''`) before 2024. 34,524 of 39,825 candidate lines have a party name. Missing names are mostly unmatched codes: 4,823 lines before 2024 (for example 2006 prints `DEM`/`REP` while that year's list uses `D`/`R`, plus fusion and write-in codes) and 478 lines in 2024 (blank or fusion codes).
- **FEC ids:** 34,498 candidate lines carry `fec_ids`, but they are kept as printed and are **not** joined to a person here (see below). No name matching.
- **Winner marks exist only for some years:** general winners for 2012-2022, primary winners for 2020 and 2022. In 2002-2010 and 2024 nobody is marked; compare votes instead. Marks are as published (`W`, `W*`, `W (Runoff)`, `WW`, `**`), not normalized. One 2016 Connecticut Senate line has a blank `office`; it is retained.

### Congressional district income (`mart_congressional_district_income`)

IRS Statistics of Income district tax data, all returns (`agi_stub = 0`): 2,616 rows = six tax years (2018–2023) × 436 districts per year (435 voting plus DC). All 436 match a boundary at the year's vintage: 2019 for the 116th, 2021 for the 117th, 2023 for the 118th. The source has 444 district codes across all years. California district `0653` exists in 2018–2022 and not 2023; that is a source-key change, not a missing tax year. DC is mapped from IRS code `1100` (state `11`, district `00`) to `1198` to match `core.geography` and the boundaries. The 119th Congress (TIGER 2024) is not in this file.

Social Security, pensions and IRA distributions are the **taxable** part only. Not published, so NULL: pensions and IRA distributions in 2018, tax-exempt interest and rental and royalty income before 2022. The refundable child tax credit was the additional child tax credit only until 2020. Credits do not always equal tax before minus tax after credits: South Carolina 4 in 2019 is 12% apart in the IRS file itself.

### School district finance and poverty (`mart_school_district_finance_year`)

Census F-33 finance joined to SAIPE school-district child poverty: 487,470 rows, 1992–2024, 51 state FIPS codes, and 17,570 distinct `nces_id` values. The grain is year × state × `system_id`; because `system_id` changes after 2022, follow a system by `nces_id`, but 10 `(year, state_fips, nces_id)` groups have two systems, so `nces_id` is not unique within a year. Use the row's `district_year_key` for uniqueness.

- **Poverty status:** 378,980 matched; 74,376 `no_poverty_data_for_year`; 32,670 `not_in_poverty_file`; 1,161 `no_nces_id`; 283 `invalid_nces_id`. The year check comes first, so 1992–1994, 1996 and 1998 report no poverty file rather than an id problem. The 2025 poverty file has no finance rows yet.
- **Zero pupils:** 33,297 rows have `pupils = 0`; all per-pupil dollar metrics are NULL there.
- **Samples:** 1993 and 1994 are samples in 9 and 7 states (27,490 rows) with weights. Never sum raw totals or local revenue across systems; agencies and districts double-count. Federal and state revenue add up safely.
- **Geography coverage:** 485,291 rows have a valid `school_district_geoid`; 423,366 of those (13,140 of 17,514 distinct ids) match current `core.geography` type `school_district_combined` (13,292 current ids). In 2024, 13,005 of 14,077 systems match the current geography; closed, changed or non-geographic systems do not.

## Missing links and traps

1. **Organizations are not cross-linked across identifier systems.** `core.organization` has 1,975,952 rows. `core.organization_identifier` holds 916,393 `ein`, 910,651 `uei`, 130,669 `senate_lda_client`, 14,967 `senate_lda_registrant` and 3,272 `ocd` identifiers. **Zero** organizations have identifiers from more than one namespace. Linking tax returns, federal awards, lobbying and state legislative records needs an official bridge or a reviewed identity method; do not match names. No free official EIN↔UEI bridge was found yet: GSA SAM.gov public entity data exposes UEI but treats TIN/EIN as Sensitive/CUI, and the FAC API returned `403 API_KEY_MISSING` with unverified fields/terms. Tracked in #506 / `CLO-382`.
2. **Most FEC election candidate ids do not reach a person.** 34,498 of 39,825 candidate lines carry printed `fec_ids` (19,315 distinct ids): 19,314 match the FEC candidate-id shape, and one malformed id (`H81D02064`, 2012 House entry 1148, Simpson, Mike) matches no identifier. 14 candidate lines keep a misprinted id only in `fec_id_printed` (13 printed-only; 1 also has a parsed id); misprints are evidence, never corrected or matched. 1,513 distinct printed ids are in `core.person_identifier` (`namespace = 'fec'`), covering 1,427 people and 7,307 candidate lines; the whole `fec` namespace holds 1,740 ids for 1,534 people. Of those 1,427 people, 1,426 have a BioGuide id and cover 7,119 lines; one person (188 lines) has no BioGuide id. 37 candidate lines carry more than one printed id: 5 reach one person (all BioGuide-identified), 32 reach none; none are ambiguous today. The `fec.election_results` `person_join` gate is **blocked**. A pending-review contract `fecelections` (`inventory/contracts/fec_elections.yaml`, disabled) proposes the exact id route to a unique BioGuide person only; it does not take effect until the operator approves it. The election mart therefore keeps `fec_ids` as printed and attaches no `person_id`. Tracked in #503 / `CLO-379`.
3. **Election code and map gaps.** 2024 has 1,261 ballot-only lines with no vote totals; 5,301 candidate lines have no party name (4,823 before 2024, 478 in 2024). Historical district maps lack territorial delegates before the 119th, and the 2024 map has three undefined `ZZ` rows. These are source coverage limits, not reasons to infer a value.
4. **School district geography and poverty are incomplete by design.** 61,925 rows with a valid NCES id do not match the current school-district geography list, and 32,670 rows with a valid id are absent from that year's poverty file. Keep the finance row; filter on `poverty_match_status` or join to a source-year map rather than dropping the row.
5. **Government finance has no study mart yet.** Census `slsstab1` annual summary workbooks exist for 2017–2022 (for example `22slsstab1.xlsx`, sheet `2022_US_WY`) and contain published summary lines such as line 1 `Revenue`, line 2 `General revenue` and line 54 `Expenditure` by state and government level. They are retained in the data lake but not loaded: `ingestion/government_finance.py` reads only the fixed-width individual-unit `.txt` files. Census's 2023 and 2024 directories publish no `slsstab1` summary workbook yet (only the individual-unit zip, methodology PDF and response-rate workbook). The loaded `fact.government_finance_total` for 2024 (`edition = ''`) has 22,810 rows and 216 item codes, with six untitled codes (`T18`, `X50`, `X62`, `X71`, `X80`, `Z01`), so no total code or derivation is established for those years. Amounts are in thousands; only years ending in 2 or 7 cover every government; 2017 changed the item-code scheme. Use `fact.government_finance_total` for a state, never a sum of `fact.government_finance_item`, and filter `edition`. Tracked in #505 / `CLO-381`.
6. **OpenStates people are only partly bridged.** `core.openstates_person_link` has 46,026 rows. After `research-db relink-openstates-people-records` ran on 2027-01-02, 45,195 carry `person_id` and all match an `openstates` or `ocd` identifier owner, covering 20,436 distinct people; 831 have NULL `person_id`. The relink filled 161 links and cleared or reassigned zero; it also filled 275 membership links, 33 person names, 5 offices and 288 sources, with zero clears or reassignments. Of the 831 remaining NULLs: 6 point only to `ocd-person/355be281-2f88-4108-b894-62c54b67fba3`, an undecided `ingest.identity_conflict` (`multiple_owners`), and stay unlinked; all 831 have no current identifier owner, from 810 distinct chosen printed ids (809 have no jurisdiction on `core.openstates_person`, 2 are place-scoped, mostly local officials not promoted to `core.person`). The command is idempotent and uses only OpenStates numbers. Treat it as a partial bridge, not a complete foreign key. Tracked in #504 / `CLO-380`.
7. **District history is not one map.** `mart_district_metric_history` has no 2021 vintage and has 264 rows with no `boundary_vintage`; `mart_congressional_district_period` is 119th-only. Always carry `boundary_vintage` when joining district figures across years.

## Example study joins

```sql
-- County health next to the county-year panel
SELECT h.county_name, h.data_year, h.measure_id, h.data_value,
       c.poor_0_17_pct, c.uninsured_under_65_pct
FROM mart.mart_county_health_year h
JOIN mart.mart_county_year c
  ON c.county_geoid = h.county_geoid AND c.year = h.data_year
WHERE h.county_geoid = '48413'
  AND h.measure_id = 'DEPRESSION'
  AND h.data_value_type_id = 'CrdPrv'
ORDER BY h.data_year;

-- House results next to district income on the same boundary vintage
SELECT e.election_year, e.district_geoid, i.tax_year,
       i.adjusted_gross_income_per_return_dollars
FROM (
    SELECT DISTINCT election_year, district_geoid, district_boundary_vintage
    FROM mart.mart_federal_election_results
    WHERE office = 'H' AND stage = 'general'
      AND election_year BETWEEN 2018 AND 2022
) e
JOIN mart.mart_congressional_district_income i
  ON i.district_geoid = e.district_geoid
 AND i.district_boundary_vintage = e.district_boundary_vintage
 AND i.tax_year = e.election_year + 1
LIMIT 10;
```

The second join matches all 436 districts for 2018, 2020 and 2022 with `tax_year = election_year + 1`; it is a same-boundary join, not a join on district number alone.
