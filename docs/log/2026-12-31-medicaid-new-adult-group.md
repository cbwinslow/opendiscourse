# Medicaid's new adult group has a loader

2026-12-31, CLO-344. Schema: four tables and a view (migration `f2c9a7e4b618`). Not loaded into the live database yet.

- `load-statistics medicaid_new_adult_group --year 2026` reads both CMS files: 7,854 rows of enrollment (138 months) and 2,622 of spending (46 quarters), for 56 states and areas and the nation.
- The states add up exactly to the national row in all 126 months and 46 quarters that have one. CMS prints none for October 2016 to September 2017.
- The files' addresses hold the release date, so `census_files.yaml` can now name a dataset in a publisher's `data.json` (`catalog:`), and a new release becomes a new version of the same file.
- Formats that would have gone wrong unnoticed: 12 negative amounts in parentheses, N/A beside blank and 0, and year and month printed in each other's column.
- Next: the study in `docs/research/medicaid-expansion` reads the tables, with the same results.
