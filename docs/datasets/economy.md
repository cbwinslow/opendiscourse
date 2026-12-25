# Economic series and county businesses

National time series, interest rates, and the yearly count of businesses in every county.

| Table | One row is | Load with |
|---|---|---|
| `fact.measurement`, `dataset_id = 'fred.series'` | a FRED series on a date; the list is `inventory/core_fred_series.yaml` | `bootstrap fred-core` |
| `fact.measurement`, `bls.cpi` and `bls.laus` | consumer prices; five national employment series | `bootstrap bls-core` |
| `fact.business_pattern` | a county, industry and year: businesses, jobs, pay, 2000-2023 | `load-business-patterns` |

GDP, inflation (PCE), income, saving, profits and government budgets come straight from their publisher in `fact.national_account`: see [National statistics](national-statistics.md). Use it instead of
the FRED series `GDP` (`A191RC`), `GDPC1` (`A191RX`), `PCEPI` (`DPCERG`) and `PCEPILFE` (`DPCCRG`): the values were compared and are the same, apart from later revisions.

County figures for jobs, pay, income, poverty, house prices and more are in [National statistics](national-statistics.md).

**Not here yet:** unemployment by state and county. The `bls.laus` rows are national.

## Traps
- **Series are revised.** The same `period_start` can occur with several `vintage_date`; the newest is the current figure.
- **Units differ by series.** The label in the list names them (percent, billions of dollars, index).
- **Business counts: withheld figures are empty**, not zero, and `flags` says so.
- **Industries overlap.** `naics = '------'` is the county total and longer codes are parts of shorter ones. Never add up all rows. Codes are revised every five years.
- **Two sources count jobs differently.** Business patterns leave out most government workers and farms; the [jobs and wages table](national-statistics.md) includes them.
- **Before sharing FRED data, read its terms:** https://fred.stlouisfed.org/legal/ does not allow its content in another database without written permission. Whether the project keeps these series is open
  ([night work, question 2](../NIGHT-WORK.md#questions-for-the-operator)). This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.
- FRED is run by the Federal Reserve Bank of St. Louis. Copyrighted and non-government series are left out of our list.

## Example
```sql
SELECT DISTINCT ON (period_start) period_start, value_numeric FROM fact.measurement
WHERE dataset_id = 'fred.series' AND field_id = 'UNRATE' ORDER BY period_start DESC, vintage_date DESC LIMIT 12;

SELECT g.name, b.establishments, b.employment FROM fact.business_pattern b JOIN core.geography g USING (geography_id)
WHERE b.release_year = 2023 AND g.geography_type = 'county' AND g.geoid = '24031' AND b.naics = '------';
```

[Field list for business patterns](../../inventory/fields/census.business_patterns.yaml).
