# Districts: maps, people, jobs, taxes, awards

Congressional and state legislative districts, their borders through time, and figures published for them.

| Table | One row is | Load with |
|---|---|---|
| `core.geography`, `core.geography_boundary` | an area; its border in a given year | `load-boundaries`, `load-historical-districts` |
| `core.division`, `core.division_boundary` | a political seat; the border it had in a Congress | same |
| `core.geography_crosswalk` | how much of an old area lies in a new one | `load-district-crosswalk` |
| the same, `metadata->>'family' = 'connecticut_regions'` | Connecticut's counties, tracts and block groups of 2020 and what they became in 2022 | `load-district-crosswalk` |
| `fact.cvap_estimate` | citizens of voting age, by race and district, 2016-2024 | `load-cvap` |
| `fact.cbp_district_estimate` | businesses, jobs and pay by industry, 2018-2023 | `load-cbp-districts` |
| `fact.irs_soi_district_value` | one income tax figure, 2018-2023 | `load-irs-soi-districts` |
| `fact.lodes_district_measure`, `lodes_district_flow` | jobs by where people live or work; and between districts, 2002-2024 | `load-lodes` |
| `fact.award_district_total` | federal awards ([guide](usaspending.awards.md)) | `load-award-districts` |

- **Start with** `mart.mart_congressional_district_period` (one wide row per district and Census survey) or `mart.mart_district_metric_history` (one row per figure and year).
- **Study marts:** `mart.mart_congressional_district_income` holds IRS district income for 2018–2023 (436 districts, `district_geoid` plus `district_boundary_vintage`). Join district figures on `district_geoid` **and** `boundary_vintage`: odd first years for the 108th–118th, 2024 for the 119th. The [join map](joins.md) has the measured coverage and gaps.
- **Who represents it:** `mart.mart_district_members`, by `district_geoid`: two digits for the state and two for the district (`2408`), `00` for a state with one seat.
- **Maps for every Congress since 1789** come from Lewis, DeVine, Pitcher and Martis, *Digital Boundary Definitions of United States Congressional Districts* (UCLA).

## Traps
- **A district number is not a place.** Borders are redrawn after each census and sometimes between. Compare two years only if `boundary_id` is the same, or use the crosswalk.
- **Each source uses its own map.** `boundary_id` and `congress` say which. Tax figures for 2023 use the 118th Congress's districts.
- **ZIP codes do not fit in districts.** Never assign a ZIP code to a single district.
- **Margins of error matter.** For small groups the margin (`cvap_moe`) can be larger than the figure.
- **Withheld is not zero** in jobs and tax figures; look at the flag columns.
- **The job files leave some states out in some years**, because those states did not send data. Do not read a missing state as no jobs.

## Example
```sql
SELECT o.label, m.full_name, m.role FROM mart.mart_district_members m JOIN core.division o USING (division_id) WHERE m.district_geoid = '2408';

SELECT release_year, metric_id, value, margin_of_error FROM mart.mart_district_metric_history
WHERE district_geoid = '2408' ORDER BY release_year DESC, metric_id;
```

Field lists: [borders](../../inventory/fields/census.tiger.yaml), [historical districts](../../inventory/fields/ucla.lewis_districts.yaml), [voting-age citizens](../../inventory/fields/census.cvap.yaml),
[businesses](../../inventory/fields/census.cbp_district.yaml), [taxes](../../inventory/fields/irs.soi_congressional.yaml), [jobs](../../inventory/fields/census.lehd_lodes.yaml). Decision: [ADR 0006](../adr/0006-district-period-and-packed-acs.md).
