# EPA federal environmental enforcement cases (`epa.cases`)

Source: [U.S. EPA ECHO `case_downloads.zip`](https://echo.epa.gov/files/echodownloads/case_downloads.zip) — public-domain national archive (~79 MB ZIP, 22 relational CSVs, zero authentication).

## What a row is

- **`fact.epa_case_enforcement`**: 137,469 federal enforcement cases (`CASE_ENFORCEMENTS.csv`, all 25 columns typed).
- **`fact.epa_case_facility`**: 206,078 case-to-facility links (`CASE_FACILITIES.csv`); joins directly to `fact.epa_echo_facility.registry_id`.
- **`fact.epa_case_penalty`**: 125,901 penalty/settlement rows (`CASE_PENALTIES.csv`: federal, state/local, SEPs, compliance costs, cost recovery, collected).
- **`fact.epa_case_defendant`**: 203,012 named defendants (`CASE_DEFENDANTS.csv`; never name-matched to `core.person`).

## How to load

```bash
uv run research-db load-epa-cases
uv run research-db load-epa-cases --refresh
```

## Example query

```sql
SELECT e.fiscal_year, e.state_code, count(*) AS cases, sum(p.fed_penalty) AS fed_penalties
FROM fact.epa_case_enforcement e
JOIN fact.epa_case_penalty p USING (snapshot_id, activity_id)
WHERE e.fiscal_year >= 2020
GROUP BY 1, 2
ORDER BY 1 DESC, fed_penalties DESC NULLS LAST
LIMIT 15;
```
