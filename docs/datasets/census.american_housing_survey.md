# American Housing Survey

One record per home that was surveyed, with its people, costs, repairs and neighbourhood, 1973-2023. Use it for the condition and cost of housing.
It has national and metropolitan samples; it does not describe states, counties or districts.

| Table | One row is |
|---|---|
| `fact.ahs_record` | one home, person, move (`rmov`, `omov`), mortgage or renovation project (`project`), with its codes and numbers in two lists |
| `fact.ahs_column` | one published column of one file: code or number, and its place in the list |
| `fact.ahs_file` | one loaded file, with its record count and source |

- **Load:** `research-db load-housing-survey --year 2023`. It fetches missing files, compares every stored record with the file, and commits only if all match.
- **Read a column:** `fact.ahs_values(year, sample, record_type, column)` gives `control`, `record_number` and the `code` or `number`. An unknown column is an error.
- **Join** homes to people, mortgages and projects of the same year and sample on `control`.
- **Years:** none in 2000, 2006 and later even years. Some years have only a national or only a metropolitan sample; `fact.ahs_file` lists what exists.
- **Early files** (through 1996) have one record per home, with people in numbered columns. Later years have a file per kind of record.

## Traps
- **Always use the weight.** National homes: `WEIGHT`, but `WGT90GEO` in 2001-2013.
- Never add the national and metropolitan samples together.
- Names and codes change at each redesign (1985, 1997 and 2015 are the largest breaks in the column lists). Check that year's documentation.
- Codes such as `-6` (not applicable) and `-9` (not reported) are kept as published. Exclude negative values before averaging amounts.
- `control` numbers were reassigned in 2015, so homes cannot be followed across that year with them.

## Example: occupied homes in 2023
```sql
SELECT round(sum(w.number)) AS homes
FROM fact.ahs_values(2023, 'national', 'household', 'WEIGHT') w
JOIN fact.ahs_values(2023, 'national', 'household', 'INTSTATUS') i USING (record_number) WHERE i.code = '1';  -- 133.2 million
```

Publisher: <https://www.census.gov/programs-surveys/ahs.html>; files: <https://www2.census.gov/programs-surveys/ahs/>.
