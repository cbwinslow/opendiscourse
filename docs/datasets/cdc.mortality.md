# CDC NCHS mortality & census-tract life expectancy (`cdc.mortality`)

Source: [CDC NCHS (`data.cdc.gov`)](https://data.cdc.gov/) — official public-domain mortality and life-expectancy exports (zero authentication).

## What a row is

- **`fact.cdc_leading_cause_death`** (`bi63-dtpu`, 10,868 rows): state × year × leading cause of death with age-adjusted death rate.
- **`fact.cdc_weekly_death`** (`u6jv-9ijr`, 481,140 rows): weekly counts of death by jurisdiction and select causes.
- **`fact.cdc_life_expectancy_tract`** (`5h56-n989`, 73,121 rows): U.S. life expectancy at birth by state and **census tract** (`2010–2015`); joins to `core.geography` on `tract_geoid`.

## How to load

```bash
uv run research-db load-cdc-mortality
```

Every dataset checks its parsed CSV row count against SODA `$select=count(*)` before committing.
