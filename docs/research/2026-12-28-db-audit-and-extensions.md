# Database Audit & PostgreSQL Extension Plan (2026-12-28)

Linked issues:
- Linear `opendiscourse.com` (`P-CLO-1`): **CLO-308**, **CLO-309**, **CLO-310**, **CLO-311**
- GitHub: **#366** (CLO-308), **#367** (CLO-309), **#368** (CLO-310), **#369** (CLO-311)

## Live Baseline Summary (PostgreSQL 17, port 5434, 749 GB)

- **Schema sizes:** `fact` 390 GB (248 tables), `stage` 128 GB (9 tables), `core` 78 GB (63 tables), `treasury` 3.7 GB (189 tables), `mart` 1.6 GB (18 tables), `catalog` 1.37 GB (13 tables), `ingest` 1.24 GB (14 tables).
- **TimescaleDB hypertables (4, all compressed):** `fact.acs_area_value` (2,856 chunks), `fact.decennial_value` (752 chunks), `fact.fec_individual_item` (312 chunks), `fact.jobs_and_wages_year` (36 chunks).
- **Native partitioned parent:** `fact.federal_award_year` is **already natively partitioned** via `LIST (fiscal_year)` across 24 partitions (`2007`–`2030`, 127 GB total), with `PRIMARY KEY (fiscal_year, award_key)`.
- **Bills & full-text search:**
  - `core.bill` (~1.78M rows), `core.bill_action` (~14.78M), `core.bill_sponsorship` (~10.97M), `core.bill_subject` (~3.98M), `core.bill_document` (~1.60M), `core.bill_summary` (~396K), `core.bill_amendment` (61.6K), `core.bill_cbo_cost_estimate` (17.8K), `core.document` (~12.47M), `core.document_chunk` (~7.22M).
  - GIN/FTS indexes exist on `core.bill` (`bill_title_fts_idx`, `bill_title_trgm_idx`) and `core.document_chunk` (`document_chunk_text_fts_idx`).
  - Confirmed gaps: `core.amendment_action`, `core.amendment_cosponsor`, and `core.amendment_text` all have **0 rows** (`amendment-votes-exist` = `not_loaded`).
  - Failed bill artifacts (**910**): Congress **93** (`477`), Congress **94** (`432`), Congress **106** (`1`).
- **Data types:** **0 `varchar` / `char` columns** across all warehouse schemas (`text`: 17,622 columns — optimal in PostgreSQL). Candidate leading-zero/code numeric columns flagged by `scripts/db_audit.py`: `core.voteview_member.district_code`, `fact.cps_voting_person.{gestfips,gtindvpc,hephoneo,hxphoneo,prdtind1,prdtind2}`. Candidate text-encoded dates: `cbo_open_data_snapshot.catalog_generated_at`, `epa_tri_snapshot.epa_version_date`, `fbi_crime_agency.nibrs_start_date`, `fbi_crime_series_file.{last_refresh_date,max_data_date}`, plus 3 `treasury` issue-date columns.
- **Keys & indexes:** Only **1 warehouse table** lacks a primary key (`fact.decennial_value`), plus **186 `treasury` tables**. **293 foreign keys** lack a leading-column index. **37 regular views**, **0 materialized views**.
- **Artifacts (`ingest.artifact`):** `loaded` **1,549,584** | `downloaded` **30,744** | `failed` **918** | `skipped` **54**.
- **Data checks (`ingest.data_check`):** **66 pass** | **7 fail** | **2 could_not_run** | **2 not_loaded**.
  - `could_not_run` (both `statement_timeout`): `census.acs_5_bulk / area-tables-add-up`, `census.saipe / statistics-years-complete`.
  - `fail`:
    - `bls.laus / unemployment-adds-up` (1): Michigan `199807` counties differ from state by >0.1% of labor force.
    - `census.acs_5_bulk / area-tables-complete` (1): **2021 5-year: 189 tables held, 1,145 published**.
    - `census.decennial / census-tables-complete` (1): **2000 `decennial_sf1`: 5 tables held, 286 published**.
    - `congress.nominations / executive-business-complete` (3): treaties missing 1 each in Congresses 108, 109, 110.
    - `congress.nominations / nominations-complete` (17): count mismatches on older PNs (e.g., `PN1047` of 97, `PN166` of 107, `PN33` of 97).
    - `disclosures.financial / trades-after-filing` (64): trade dates after filing date in source filings (e.g., `20000456`, `20000757`, `20001179`).
    - `fec.campaign_finance / donations-complete` (18): older cycles (`1982`, `1984`, `1986`, `1988`, `1990`, `1992`, …) not completely loaded.

## PostgreSQL Extensions

### Live enabled extensions (37 total as of 2026-12-28)

- **Previously enabled (9):** `btree_gin`, `pg_trgm`, `pgcrypto`, `plpgsql`, `postgis 3.6.4`, `postgres_fdw`, `timescaledb 2.32.3`, `unaccent`, `vector 0.8.5`.
- **Enabled live without restart (15):** `amcheck`, `bloom`, `btree_gist`, `citext`, `fuzzystrmatch`, `intarray`, `ltree`, `pg_buffercache`, `pg_freespacemap`, `pg_prewarm`, `pg_visibility`, `pg_walinspect`, `pgstattuple`, `tablefunc`, `tsm_system_rows`.
- **Installed via PGDG & enabled live (13, including `pg_stat_statements` after quiet-window restart):** `age 1.7.0`, `first_last_agg 0.1.4`, `h3 4.2.3`, `h3_postgis 4.2.3`, `hypopg 1.4.6`, `periods 1.2`, `pg_partman 5.5.1` (schema `partman`), `pg_repack 1.5.3`, `pg_stat_statements 1.11`, `postgis_raster 3.7.1`, `roaringbitmap 1.3`, `rum 1.3`, `tdigest 1.4.7`.

> **Config gotcha:** `ALTER SYSTEM SET shared_preload_libraries = 'timescaledb,pg_stat_statements'` double-quoted the string in `postgresql.auto.conf`, causing PG startup failure until rewritten as single-quoted `shared_preload_libraries = 'timescaledb,pg_stat_statements'`.

### Follow-up verification notes (2026-12-28)

- **`census.acs_5_bulk` 2021 5-year is complete:** `fact.acs_area_table` holds all **1,145** tables for `(window_years=5, release_year=2021)` (the earlier `fail` result of `189` was stale).
- **`census.decennial` 2000 `decennial_sf1` is genuinely incomplete:** only **5 / 286** tables held (while 2020 `cd118`, `cd119`, and `dhc` hold all **249** each).
- **`fact.acs_bulk_estimate` (105 GB):** confirmed **0 dependent views**.
- **Top unindexed FKs on largest tables:** nearly all are `source_artifact_id` / `source_payload_id` provenance links (do not blind-index; use `hypopg` to verify query benefit first).

## Coordination Note (2026-12-28)

Active sibling worktrees/PRs observed during audit (left untouched):
- PR `#365` (`od-wt-doctor`): `feat/doctor-command`
- PR `#363` (`od-wt-otel-cleanup`): `feat/otel-spans-and-provider-cleanup`
- PR `#335` (`od-wt-bls`): `feat/bls-files`
- Active systemd unit: `od-queue@bls.service` (`unemployment.sh` sleeping on quota window).
