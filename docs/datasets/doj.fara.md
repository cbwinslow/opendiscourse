# DOJ Foreign Agents Registration Act (FARA) (`doj.fara`)

- **Source URL:** https://efile.fara.gov/bulk/zip/
- **License:** US Government Public Domain
- **Coverage:** Daily snapshots of all 4 bulk CSV archives (~5.0 MB total compressed, **225,158 rows** on 2026-12-27):
  - `FARA_All_Registrants.csv` — 10 columns, 7,117 rows
  - `FARA_All_ForeignPrincipals.csv` — 12 columns, 17,822 rows
  - `FARA_All_ShortForms.csv` — 12 columns, 44,836 rows
  - `FARA_All_RegistrantDocs.csv` — 8 columns, 155,383 rows
- **Format quirks handled:** A handful of rows in `FARA_All_ForeignPrincipals.csv` contain unescaped quotes inside `Foreign Principal` that shift later columns right (putting text in date columns). Rather than crashing or dropping those rows, invalid date fields become `NULL` and the full verbatim row is preserved in `raw_record` JSONB (counted in `fact.doj_fara_snapshot.shifted_row_count`).

## Running

```bash
uv run research-db load-doj-fara
uv run research-db load-doj-fara --no-download
uv run research-db check-data --only doj-fara-complete
```
