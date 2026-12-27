# EPA Safe Drinking Water Act (`epa.sdwa`)

National public-domain archive (`SDWA_latest_downloads.zip`, ~532 MiB compressed, ~4.9 GiB uncompressed) from EPA ECHO containing **11 CSV files** and **22,834,127 rows** (as of 2026Q3, last modified 2026-10-14):

- `fact.epa_sdwa_pws` — 434,757 public water systems (population served, source water, owner type, state/ZIP).
- `fact.epa_sdwa_geo_area` — 579,080 served geographic areas (state, county, city, ZIP, ANSI entity, tribal code).
- `fact.epa_sdwa_service_area` — 423,195 service area classifications.
- `fact.epa_sdwa_facility` — 1,562,433 treatment plants, wells, intakes, and seller links.
- `fact.epa_sdwa_event` — 415,525 compliance milestones and schedule events.
- `fact.epa_sdwa_lcr_sample` — 939,373 Lead and Copper Rule tap water sampling results.
- `fact.epa_sdwa_pn_violation` — 391,114 public notification violation associations.
- `fact.epa_sdwa_site_visit` — 2,532,428 sanitary surveys and site visit evaluations.
- `fact.epa_sdwa_violation` — 15,550,611 violations and enforcement actions (health-based flags, contaminant codes, federal/state MCLs, return-to-compliance dates).
- `fact.epa_sdwa_ref_code` — 2,376 code-value lookup rows.
- `fact.epa_sdwa_ref_ansi` — 3,235 ANSI state/county area lookup rows.

## Load and verify

```bash
uv run research-db load-epa-sdwa
uv run research-db check-data --only epa-sdwa-complete
```

## Joining

Join systems to violations, samples, visits, and served geographies on `pwsid`. Join to Census geographies via `state_served` + `ansi_entity_code` / `county_served` or `zip_code_served` / `zip_code`.
