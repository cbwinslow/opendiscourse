# Census survey records (ACS public use microdata)

One row per anonymous person or home that answered the American Community Survey, every year since 2000. Use it for questions no published
table answers. For totals of a county, district or town use the ACS area tables instead.

| Table | One row is |
|---|---|
| `fact.acs_pums_person` | one person in one survey year (`survey_year`, `serialno`, `sporder`) |
| `fact.acs_pums_housing` | one home, or one group-quarters place, in one survey year (`survey_year`, `serialno`) |
| `fact.acs_pums_file` | one loaded file, with its record count and kind of weight |
| `fact.acs_pums_column` | one column of one file: filled values, blanks, how numbers were printed |
| `fact.acs_pums_control_total` | the publisher's own totals by state; `fact.acs_pums_control_comparison` puts ours beside them |

- **Load:** `research-db load-survey-records --year 2024` (2000-2024). It downloads what is missing, compares every stored value with the
  file, and commits only if all match. Exit code 2 means loaded, but a publisher total differs.
- **Columns** keep the publisher's names in lower case. Amounts, ages, weights and inflation factors are numbers. Codes are text with their
  leading zeros. A column that was not asked in a year is empty that year; `acs_pums_column` tells this apart from a blank answer.
- **Always use the weight.** One record stands for many: people `sum(pwgtp)`, homes `sum(wgtp)`. `pwgtp1`-`pwgtp80` and `wgtp1`-`wgtp80`
  (2005 onward) give margins of error.
- **Join** people to their home on `survey_year` and `serialno`.

## Traps
- 2007 prints the insurance cost (`insp`) 10000 as `01E4` for 334 homes; it is stored as 10000.
- `puma` is an area of about 100,000 people, and its boundaries change after each census. In 2000-2002 it holds a state code: do not use it as an area.
- The state is in `st` until 2022 and in `state` from 2023. Person files name no state in 2000-2004: join the person's home to get it.
- Money is in that year's printed dollars. Multiply by `adjinc / 1000000.0` (income) or `adjhsg / 1000000.0` (housing costs); the factor
  was called `adjust` through 2007. That only levels the months within one survey year, not prices between years.
- 2000-2004 has no Puerto Rico and no people in group quarters such as dormitories and prisons; group quarters start in 2006.
- 2020 for the states comes from the publisher's one-year file with experimental weights. Puerto Rico 2020 exists only in the 2016-2020 file and
  has five-year weights, so its weights add up to about a fifth of the population. Leave it out of 2020 sums.
- Codes change between years (relationship was `rel`, then `relp`, now `relshipp`). Check that year's dictionary.
- Never try to identify a person.

## 1996-1998: test counties only
Before the survey covered the country, Census tried it out in seven county areas. Those records are in `fact.acs_test_county_housing` and
`fact.acs_test_county_person`. **Never add them to national or state figures**: `state` names the state a county lies in, not the whole state.

| `state` | County | Years |
|---|---|---|
| 12 | Broward, Florida | 1996-1998 |
| 36 | Rockland, New York | 1996-1998 |
| 41 | Multnomah, Oregon | 1996-1998 |
| 31 | Douglas, Nebraska | 1997, 1998 |
| 39 | Franklin, Ohio | 1997, 1998 |
| 48 | Fort Bend and Harris, Texas | 1997, 1998 |
| 45 | Kershaw and Richland, South Carolina | 1998 |

- **Load:** `research-db load-test-counties` (all three years at once, 12 MB). Every line is rebuilt from the database and must equal the original.
- Names and codes differ from later years: the weights are `houswgt` and `pwgt`, and ownership is `tenure`. Read the
  [1996-1998 dictionary](https://www2.census.gov/programs-surveys/acs/tech_docs/pums/data_dict/PUMSDataDict96_98.pdf).
- In utility costs 1 means "included in rent or condo fee" and 2 means "no charge", not dollars. Dollars times `adjust98 / 1000000.0` level the
  months within the year. Large amounts are capped by the publisher.
- Join people to homes on `survey_year`, `state` and `serialno`.
- **Broward is not comparable over time:** its weights add up to about 450,000 people in 1996 and 1997 but 1.49 million in 1998. The earlier files evidently
  cover only part of the county; the publisher's documents we hold do not say which part. The other areas stay level from year to year.
- The 1996 New York archive also holds Nebraska's 1997 files (same bytes, 1997 factor). They are stored once, as 1997.

## Example: median-style question, share of renters paying half their income or more, by state
```sql
SELECT coalesce(state, st) AS state_fips, round(100.0 * sum(wgtp) FILTER (WHERE grpip >= 50) / sum(wgtp), 1) AS percent
FROM fact.acs_pums_housing WHERE survey_year = 2024 AND ten = '3' AND grpip IS NOT NULL GROUP BY 1 ORDER BY 2 DESC;
```

Publisher: <https://www.census.gov/programs-surveys/acs/microdata.html>; files and dictionaries: <https://www2.census.gov/programs-surveys/acs/>.
