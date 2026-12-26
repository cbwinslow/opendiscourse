# The Treasury's own figures (Fiscal Data)

Federal debt by the day, what the government takes in and spends, auctions of Treasury securities, interest cost, trust funds, exchange rates and the
unemployment loans of the states: every table of the Treasury's [Fiscal Data](https://fiscaldata.treasury.gov/) service.

| | |
|---|---|
| Tables | 186, one for each the Treasury publishes, in the schema `treasury` |
| Years | Different for each table; the yearly debt goes back to 1790, auctions to 1979, the daily debt to 1993 |
| Load | `research-db load-treasury` (no key; a rerun fetches only what changed) |
| One table only | `research-db load-treasury --table debt_to_penny` |
| Licence | Free, without restriction ([documentation](https://fiscaldata.treasury.gov/api-documentation/)) |

## Find the right table

`treasury.published_table` says what each table is about and what one row means. `treasury.published_column` explains every column.

```sql
SELECT table_name, title, row_means, first_date, last_date FROM treasury.published_table WHERE title ILIKE '%interest%' ORDER BY 1;
SELECT column_name, title, meaning FROM treasury.published_column WHERE table_name = 'debt_to_penny' ORDER BY position;
```

## Examples

```sql
-- Federal debt at the end of each year, in billions of dollars
SELECT DISTINCT ON (extract(year FROM record_date)) record_date, round(tot_pub_debt_out_amt / 1e9) AS billions
FROM treasury.debt_to_penny ORDER BY extract(year FROM record_date) DESC, record_date DESC;

-- Federal taxes collected in each state (the first row is the whole country)
SELECT revenue_fiscal_year, state_nm, total_rev_collect_thous_amt FROM treasury.ffo5_internal_revenue_by_state ORDER BY 1 DESC, 3 DESC LIMIT 20;
```

## Good to know

- **The fiscal year starts in October.** The Treasury repeats year, quarter, month and day of `record_date` in up to six columns. They are checked and left out:
  use `extract(year FROM record_date + interval '3 months')` for the fiscal year.
- **Units are in the column name:** `_amt` is dollars, `_thous_amt` thousands, `_mil_amt` millions, `_pct` percent.
- **An amount can be empty because it was too small.** The tables `mspd_table_2`, `mspd_table_3`, `mspd_table_3_market` and `mspd_table_3_nonmarket` print `*` for less than $500 thousand; the column `marks` says where.
- **Many tables hold totals beside their parts.** Look at the description columns before adding rows up.
- **Ten long names are shortened,** for example `leaking_storage_tank_trust_fund_results`. `api_path` in `treasury.published_table` holds the published name.
- Each table, or year of a long table, comes from one kept file, listed in `treasury.table_file`.
- **Four small tables lack a few rows.** The Treasury states 14 more rows than it serves in `tcir_annual_table_6`, `tcir_monthly_table_4`, `tcir_quarterly_table_1` and
  `tcir_quarterly_table_2b`. Compare `stated_count` with `row_count` in `treasury.table_file`.

How it is built and why: [ADR 0014](../adr/0014-treasury-tables-as-published.md). Related: [national statistics](national-statistics.md), [economy](economy.md).
