# FBI Crime Data Explorer (`fbi.crime`)

Source: [FBI Crime Data Explorer API](https://api.usa.gov/crime/fbi/cde/) — official UCR/NIBRS law-enforcement agency rosters and monthly state-level crime series (1985–2025). Uses `FBI_API_KEY` or falls back to `CONGRESS_API_KEY` (both free `api.data.gov` keys).

## What a row is

- **`fact.fbi_crime_agency`**: one police, sheriff, or federal law-enforcement agency keyed by official `ori`, with county text, coordinates, and NIBRS reporting status, plus full JSON in `raw_record`.
- **`fact.fbi_crime_series_file`**: provenance metadata for each downloaded `(state_abbr, offense)` JSON file.
- **`fact.fbi_crime_monthly`**: monthly offense rate, clearance rate, offense count, clearance count, population, participating population, and reporting coverage % across 10 offense categories (`violent-crime`, `property-crime`, `HOM`, `RPE`, `ROB`, `ASS`, `BUR`, `LAR`, `MVT`, `ARS`).

## How to load

```bash
uv run research-db load-fbi-crime
uv run research-db load-fbi-crime --state CA --state TX --from-month 01-2020
```

## Example query

```sql
SELECT state_abbr, extract(year FROM period_month)::int AS year,
       avg(offense_rate) AS avg_monthly_rate, sum(offense_count) AS total_offenses
FROM fact.fbi_crime_monthly
WHERE offense = 'violent-crime' AND period_month >= '2020-01-01'
GROUP BY 1, 2
ORDER BY 2 DESC, 3 DESC
LIMIT 15;
```
