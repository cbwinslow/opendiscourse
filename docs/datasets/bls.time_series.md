# Prices, jobs, wages and injuries (Bureau of Labor Statistics)

Every series in BLS's bulk files: 66 surveys, from consumer prices and national employment to productivity, benefits, workplace injuries and time use. One set of tables holds them all.

## Load
1. Add `BLS_CONTACT=your-email` to `.env`. BLS asks programs how to reach their owner; the address goes to BLS alone.
2. `research-db load-bls --survey cu` loads consumer prices; without `--survey` it loads all 66 (60.6 GB to fetch, kept packed). A rerun fetches only what BLS has changed.

## Tables

| Table | One row is |
|---|---|
| `fact.bls_survey` | a survey: its letters, title, counts and years |
| `fact.bls_series` | a series: ID, title, codes, first and last period |
| `fact.bls_value` | a value of a series in a year and period |
| `fact.bls_aspect` | more about a value, such as its standard error |
| `fact.bls_code`, `fact.bls_code_column` | what a code means; which code stands in which place of `bls_series.codes` |
| `fact.bls_file` | a kept file and what it was used for |

## Ask

```sql
-- One series by its ID
SELECT * FROM fact.bls_history('CUSR0000SA0') WHERE year >= 2020;

-- Which series are there? Consumer prices of the whole country, seasonally adjusted
SELECT series_id, title FROM fact.bls_match('cu', 'area=0000', 'seasonal=S');

-- Series by words in the title. Surveys above 70,000 series, such as job projections (ep), are searched only when named
SELECT series_id, title FROM fact.bls_search(ARRAY['gasoline', 'city average']);
SELECT series_id, title FROM fact.bls_search(ARRAY['nurses'], 20, 'ep');

-- The codes a survey uses, and what they mean
SELECT name FROM fact.bls_code_column WHERE survey = 'cu' ORDER BY position;
SELECT code, title FROM fact.bls_code WHERE survey = 'cu' AND name = 'item';
```

## Good to know
- **Without SQL:** `research-db series "gasoline city average"`, then `research-db series bls:CUSR0000SETB01:M --csv`; the web explorer has the same search. The last letter is M, Q, S (half years) or A (years).
- **Use the functions** `bls_find`, `bls_history`, `bls_match`, `bls_search` and `bls_describe`. They open only the part of the table that belongs to the survey.
- **Keep the series ID, not `series_no`.** The number can change when a survey is loaded again.
- **An empty value is not zero.** BLS prints a dash when it does not publish a figure; `notes` says why.
- **Two figures for one month:** the old national employment survey (`ee`) prints 2,152 of them. We store no value and put both in `notes`.
- **Periods:** `M01`-`M12` months, `M13` the year's average, `Q01`-`Q04` quarters, `S01`-`S02` half years, `A01` the year. Do not add `M13` to the months.
- **A listed series can be empty.** In eight surveys BLS's list names years its value files lack. Without any value are 1,103 series of `sa`, 874 of `in` and 111 of `cf`.
- **Injury surveys** use new codes from 2011 on; a code of an older survey can mean something else.
- Unemployment of states, counties and cities is also in [`fact.local_unemployment`](economy.md), with places linked to Census codes.

How it is built and why: [ADR 0016](../adr/0016-bls-time-series-tables.md). Related: [national statistics](national-statistics.md), [economy](economy.md).
