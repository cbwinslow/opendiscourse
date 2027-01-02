# OpenDiscourse Research Database

Provenance-first PostgreSQL/PostGIS foundation for U.S. geography, demographics,
economics, markets, crime, elections, and public-policy research.

## Quick start

```bash
git clone https://github.com/cbwinslow/opendiscourse.git && cd opendiscourse
uv sync --extra ingest --extra spatial --extra marts
cp .env.example .env            # already set for the Docker database; or point DATABASE_URL at your own server
docker compose up -d --wait     # skip this with your own PostgreSQL 17
uv run research-db build --list # what would load, how big, which free keys are missing
uv run research-db build        # download and load it; run again to resume or update
```

[Getting started](docs/getting-started.md) walks through this. `build` runs the loads listed in `inventory/build.yaml` in
dependency order; every load is also a command of its own. See `CONTRIBUTING.md` for tests and changes.

No provider is contacted by `init-db`. Each ingestion run records the provider,
dataset, request parameters, source URL, response checksum, and raw payload so
typed facts can always be traced back to their source.

## What it holds

Congress (members, bills, votes, texts, nominations, treaties), state legislatures, campaign finance, lobbying, federal
awards, elections, district maps, and Census and other national statistics for places. The
[dataset guides](docs/datasets/README.md) say what each one covers, its gaps, and how to join it.

## Common commands

```bash
uv run research-db build --profile standard       # adds money, maps and the economy to Congress
uv run research-db refresh-congress               # bring Congress up to date
uv run research-db refresh-sources                # bring every other loaded source up to date
uv run research-db check-data                     # look for gaps, broken joins and wrong totals
uv run research-db runs anomalies                 # failed or unusual loads
uv run research-db build-marts                    # rebuild the summary views
uv run research-db storage-preview --url URL      # size of a file, before downloading it
```

`DATA_ROOT` defaults to a `./data-lake` folder in this checkout. Point it at a large, backed-up disk for a real
deployment; see [the data folder](docs/lake.md).

## Where to read more

[The studies](docs/research/README.md) made with this data are on one page. [The documentation index](docs/README.md) lists every guide, runbook and plan. The registry of sources is
[inventory/sources.yaml](inventory/sources.yaml), and the load order is [inventory/build.yaml](inventory/build.yaml).
The tables as SQL, for reading without a database, are in [docs/schema-snapshot/](docs/schema-snapshot/).

## Design rules

- Keep raw source payloads immutable and facts reproducible.
- Store boundary and dataset vintages; never overwrite historical geography.
- Preserve source identifiers alongside internal IDs.
- Use bulk data for historical backfills and APIs for incremental refreshes.
- Treat `yfinance` as a convenience feed, not a canonical production source.
- Put bill text, statutes, and reports in `core.document` and split them into
  `core.document_chunk`; embeddings are model-specific records, never the
  only retained representation of a source document.
