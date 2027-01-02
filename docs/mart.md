# Mart layer (dbt)

The `mart` schema holds purpose-built research models (bill timelines, member records, place-year panels, study marts — see `docs/archive/blueprint.md`'s layer table) built on top of the reviewed `core`/`fact` tables. They are written in [dbt](https://www.getdbt.com/) so marts get tests, documentation, and lineage.

The `mart` schema itself is created by `sql/023_mart_schema.sql` (via `research-db init-db`, like every other schema) so it always exists; dbt only owns what is inside it.

## Engine and connection

The `marts` extra pins `dbt-core>=1.9,<2` and `dbt-postgres>=1.9,<2` (see `pyproject.toml`). If a `dbt` binary from [dbt-fusion](https://github.com/dbt-labs/dbt-fusion) 2.x preview is first on `PATH`, its Postgres adapter is experimental and needs `DBT_ALLOW_EXPERIMENTAL_ADAPTERS=true` and a TCP loopback connection instead of a Unix socket. The checked-in `dbt/profiles.yml` uses TCP loopback (default port `5433` for Docker Compose; override for bare metal) and reads connection settings from `DATABASE_URL` (via `research-db build-marts`) or the `DBT_PG_*` variables:

```bash
export DBT_PG_HOST=127.0.0.1 DBT_PG_PORT=5434
export DBT_PG_USER=cbwinslow DBT_PG_DBNAME=opendiscourse
export DBT_PG_PASSWORD='...'
export DBT_ALLOW_EXPERIMENTAL_ADAPTERS=true   # only needed for dbt-fusion previews
```

`dbt` does not read `.env` files on its own; `research-db build-marts` joins `DATABASE_URL` or the `DBT_PG_*` values for you.

## Running it

```bash
# Preferred: run + test, using the app's own connection settings
uv run --extra marts research-db build-marts
uv run --extra marts research-db build-marts --select mart_federal_election_results

# Direct dbt (useful while editing models)
uv run --extra marts dbt run  --project-dir dbt --profiles-dir dbt
uv run --extra marts dbt test --project-dir dbt --profiles-dir dbt
```

- `build-marts` runs `dbt run` and then `dbt test`. Exit code `0` means both passed; `1` means a model failed to build; `2` means tables built but a dbt data test failed. `--select` automatically adds `+` so models built on the selected table are rebuilt too — replacing a table drops its dependent views without warning.
- `inventory/build.yaml` has a derived step `summaries` that runs `build-marts`, so `research-db build` rebuilds the marts after loading. The `refresh-sources` timer does **not** rebuild marts yet; run `build-marts` after a refresh or data change that feeds a mart.
- `dbt parse --project-dir dbt --profiles-dir dbt` needs no database connection. CI runs it in the `dbt` job, and `tests/test_dbt_project.py` checks the YAML files, model/YAML coverage and `ref()`/`source()` names in the fast lane.
- **dbt data tests need a populated database.** CI checks only project parsing and file consistency; the tests run when `build-marts` runs against the loaded warehouse.

## Materialization and layout

Staging models (`models/staging/`) are thin views over `core`/`fact` sources. Marts (`models/marts/`) set their own config:

- **Tables (`materialized='table'`)** for marts that are expensive to recompute or read many times, including the four study marts (`mart_county_health_year`, `mart_federal_election_results`, `mart_congressional_district_income`, `mart_school_district_finance_year`) and other large summaries.
- **Views** for lighter or always-fresh marts (for example `mart_house_disclosure_filings`, `mart_roll_call_results`, `mart_geography_year_measurement`). They are still rebuilt/checked by `build-marts` because they are dbt models.
- Each model and its dbt tests/descriptions live in `models/marts/_marts.yml` or `models/staging/_staging.yml`; sources are declared in `models/staging/_sources.yml`.

See `docs/datasets/joins.md` for the study-mart row grains, keys, coverage and join traps.
