# New York City Council bills and local laws

Every bill and local law the City Council publishes on [NYC Open Data](https://data.cityofnewyork.us/d/6ctv-n46c): 11,622 on 2026-12-24, introduced from 1998 on.

- **Row:** one bill in `core.bill`, with `jurisdiction = 'ny_nyc'`. `legislative_session` is the year it was introduced, `bill_number` looks like `1202-2025`.
- **Load:** `research-db load-local-nyc` fetches everything in one file (about 11 MB). It stops if the file holds fewer bills than the city counts, or if two bills would share a key.
- **More fields** are in `metadata`: `law_number`, `primary_sponsor`, `committee`, `summary`, and the whole published record under `raw`.

## Traps
- **The sponsor is a last name only.** It is kept as printed and never matched to a person.
- **`law_number` is null** for a bill that did not become law. The city writes `NA`; the original is in `raw`.
- **There are no votes, texts or hearings** in this file, and it lists only "Int" bills, not resolutions.
- `--limit N` fetches only the newest N, to try the loader. Such a load is a sample, not the dataset.

## Example
```sql
SELECT legislative_session AS year, count(*) AS bills, count(metadata->>'law_number') AS became_law
FROM core.bill WHERE jurisdiction = 'ny_nyc' GROUP BY 1 ORDER BY 1;
```

[Field list](../../inventory/fields/local.nyc_council.yaml)
