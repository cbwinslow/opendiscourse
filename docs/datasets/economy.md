# Economic series and county businesses

National time series, interest rates, and the yearly count of businesses in every county.

| Table | One row is | Load with |
|---|---|---|
| `fact.measurement`, `dataset_id = 'fred.series'` | a FRED series on a date; the list is `inventory/core_fred_series.yaml` | `bootstrap fred-core` |
| `fact.measurement`, `bls.cpi` and `bls.laus` | consumer prices; five national employment series | `bootstrap bls-core` |
| `fact.local_unemployment` | an area in a month: rate, unemployed, employed, labor force. States from 1976, counties, metro areas, cities and New England towns from 1990 | `load-unemployment` |
| `fact.local_unemployment_area` | an area and its Census code (`geoid`), or an area BLS does not publish (`published` is false) | the same |
| `fact.business_pattern` | a county, industry and year: businesses, jobs, pay, 2000-2023 | `load-business-patterns` |

Consumer prices and national employment can be found without SQL (all series once [`load-bls`](bls.time_series.md) has run, nine before): `research-db series "consumer prices"`, then `research-db series bls:CUSR0000SA0:M --csv`. The search gives numbers of people in full; the table has
thousands, as BLS prints them.

GDP, inflation (PCE), income, saving, profits and government budgets come straight from their publisher in `fact.national_account`: see [National statistics](national-statistics.md). Use it instead of
the FRED series `GDP` (`A191RC`), `GDPC1` (`A191RX`), `PCEPI` (`DPCERG`) and `PCEPILFE` (`DPCCRG`): the values were compared and are the same, apart from later revisions.

County figures for jobs, pay, income, poverty, house prices and more are in [National statistics](national-statistics.md).

The unemployment load needs a free BLS key and takes several days, because BLS allows 500 requests a day. Run `load-unemployment` once a day until it no longer exits with code 2; `build` does the same.
Combined metro areas and metropolitan divisions are not loaded.

## Traps
- **Series are revised.** The same `period_start` can occur with several `vintage_date`; the newest is the current figure.
- **Unemployment: month 13 is the average of the year.** Leave it out of monthly charts. Choose one `seasonally_adjusted` value too: states have both, counties and cities only unadjusted figures.
- **Unemployment: BLS puts the whole history on today's areas.** Connecticut's nine regions have figures from 1990 and its old counties have none. Other yearly county tables use the codes of their own
  time, so join Connecticut through `core.geography_crosswalk` (see [the Census survey tables](census.acs_5_bulk.md)).
- **Unemployment: a missing figure is NULL.** The note `N` means not available, as in New Orleans after the 2005 hurricane; `P` means preliminary.
- **Units differ by series.** The label in the list names them (percent, billions of dollars, index).
- **Business counts: withheld figures are empty**, not zero, and `flags` says so.
- **Industries overlap.** `naics = '------'` is the county total and longer codes are parts of shorter ones. Never add up all rows. Codes are revised every five years.
- **Two sources count jobs differently.** Business patterns leave out most government workers and farms; the [jobs and wages table](national-statistics.md) includes them.
- **Before sharing FRED data, read its terms:** https://fred.stlouisfed.org/legal/ does not allow its content in another database without written permission. Whether the project keeps these series is open
  ([night work, question 2](../NIGHT-WORK.md#questions-for-the-operator)). This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.
- FRED is run by the Federal Reserve Bank of St. Louis. Copyrighted and non-government series are left out of our list.

## Example
```sql
-- Unemployment in Montgomery County, Maryland, beside its state
SELECT u.year, a.kind, u.unemployment_rate FROM fact.local_unemployment u JOIN fact.local_unemployment_area a USING (area_code)
WHERE a.geoid IN ('24', '24031') AND a.kind IN ('state', 'county') AND NOT u.seasonally_adjusted AND u.month = 13 ORDER BY 1, 2;

SELECT DISTINCT ON (period_start) period_start, value_numeric FROM fact.measurement
WHERE dataset_id = 'fred.series' AND field_id = 'UNRATE' ORDER BY period_start DESC, vintage_date DESC LIMIT 12;

SELECT g.name, b.establishments, b.employment FROM fact.business_pattern b JOIN core.geography g USING (geography_id)
WHERE b.release_year = 2023 AND g.geography_type = 'county' AND g.geoid = '24031' AND b.naics = '------';
```

[Field list for business patterns](../../inventory/fields/census.business_patterns.yaml).
