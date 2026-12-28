# EPA Toxics Release Inventory (Basic Plus) (`epa.tri`)

- **Source URL:** https://www.epa.gov/toxics-release-inventory-tri-program/tri-basic-plus-data-files-calendar-years-1987-present
- **License:** US Government Public Domain
- **Coverage:** Calendar years **1987–2025** (39 annual ZIPs, ~50–72 MB compressed each, ~2.5 GB total compressed)
- **File types:** `1a`, `1b`, `2a`, `2b`, `3a`, `3b` (1987–2010 only; notice text after 2010), `3c` (2011–present), `4`, `5`, `6`
- **Format quirks handled:**
  - Encoding is `latin-1` (Windows-1252 smart punctuation appears in header text such as `US_1b_2025.txt`).
  - Header lines end with an 8-digit EPA date stamp (e.g., `20261021`) and occasionally a trailing empty tab.
  - Data rows can differ by ±1 tab from header count; overflow values are preserved under `_extra_N` in `payload` so nothing is silently dropped.
  - URLs are discovered dynamically from `<select id="select_year">` so revisions moving under a new `/YYYY-MM/` directory continue to resolve cleanly.

## Tables

- `fact.epa_tri_snapshot` — 1 row per loaded reporting-year ZIP archive (`reporting_year`, `epa_version_date`, `source_url`, `file_count`, `total_row_count`, artifact/run FKs).
- `fact.epa_tri_file` — 1 row per `.txt` member inside the archive (verbatim `headers jsonb`, `row_count`, `epa_stamp`, `notes`).
- `fact.epa_tri_record` — 1 row per record with typed indexed join keys (`trifid`, `document_control_number`, `cas_number`, `tri_chem_id`, `state`, `zip_code`, `latitude`, `longitude`, `primary_naics`, `parent_company_name`) plus `payload jsonb` holding every published column verbatim (92–288 columns per file type).

## Running

```bash
uv run research-db load-epa-tri            # all years 1987-present
uv run research-db load-epa-tri --year 2025
uv run research-db check-data --only epa-tri-complete
```
