# CDC PLACES local health outcomes

Source: [CDC PLACES (`data.cdc.gov`)](https://data.cdc.gov/) — official public-domain local health outcome estimates across every U.S. **county**, **place**, **census tract**, and **ZCTA** (chronic disease, mental health, disability, prevention, and health risk behaviors). Zero authentication required.

## What a row is

- **`fact.cdc_places_release`**: one downloaded CSV release per `(release_year, geography_level)`, recording the Socrata resource ID and exact row count.
- **`fact.cdc_places_measure`**: deduplicated measure dictionary keyed by `(measure_id, data_value_type_id)`.
- **`fact.cdc_places_estimate`**: one estimate for a place × measure × estimate type (`CrdPrv` crude or `AgeAdjPrv` age-adjusted), preserving confidence limits, population denominators, footnotes, and coordinates.

Every published column from the CSV is preserved (see [field list](../../inventory/fields/cdc.places.yaml)).

## How to load and join

```bash
uv run research-db load-cdc-places --year 2025
uv run research-db load-cdc-places --year 2025 --level county
```

Every load checks the CSV row count against Socrata's live `$select=count(*)` total before committing. Join to `core.geography` on official FIPS/GEOID codes (`location_id` is 5-digit county FIPS, 11-digit tract GEOID, 7-digit place FIPS, or 5-digit ZCTA).

For a county study panel, use `mart.mart_county_health_year`: 2025 release, counties only, data years 2022–2023, metadata and confidence limits, the US aggregate excluded, and a unique `county_measure_key`. Join it to `mart.mart_county_year` on `county_geoid` and `data_year = year`.

## Example query

```sql
SELECT e.state_abbr, e.location_name, m.measure, e.data_value, e.low_confidence_limit, e.high_confidence_limit
FROM fact.cdc_places_estimate e
JOIN fact.cdc_places_measure m USING (measure_id, data_value_type_id)
WHERE e.release_year = 2025 AND e.geography_level = 'county'
  AND e.measure_id = 'DEPRESSION' AND e.data_value_type_id = 'AgeAdjPrv'
ORDER BY e.data_value DESC NULLS LAST
LIMIT 15;
```
