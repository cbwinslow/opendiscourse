# EPA ECHO regulated environmental facilities

Source: [U.S. EPA ECHO Exporter](https://echo.epa.gov/files/echodownloads/echo_exporter.zip) — public-domain national bulk archive (~429 MB ZIP, 2.17 GB CSV, 133 columns, zero authentication) covering Clean Air Act, Clean Water Act, RCRA hazardous waste, Safe Drinking Water Act, Toxic Release Inventory (TRI), and Greenhouse Gas (GHG) facilities.

## What a row is

- **`fact.epa_echo_snapshot`**: one retained download of `echo_exporter.zip`, recording the exact row count and artifact checksum.
- **`fact.epa_echo_facility`**: one EPA-regulated facility keyed by `(snapshot_id, registry_id)`, with typed columns for location, county FIPS, 113th congressional district, percent minority, population density, inspections, violations, penalties, TRI releases, and GHG CO2 releases — plus all non-empty values across all 133 source columns in `raw_record` (`jsonb`).

## How to load and join

```bash
uv run research-db load-epa-echo
uv run research-db load-epa-echo --refresh
```

Reads directly from inside the retained ZIP via PostgreSQL `COPY` (never unpacks the 2.2 GB CSV to disk). Join to counties using `fac_derived_stcty_fips` (5-digit FIPS) or to `core.geography` boundaries using `(fac_lat, fac_long)`.

## Example query

```sql
SELECT fac_state, fac_derived_stcty_fips, count(*) AS facilities, sum(fac_total_penalties) AS penalties
FROM fact.epa_echo_facility
WHERE fac_total_penalties > 0
GROUP BY 1, 2
ORDER BY penalties DESC NULLS LAST
LIMIT 15;
```
