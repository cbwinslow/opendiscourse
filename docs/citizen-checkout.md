# Citizen checkout: from a clean machine to an evidence export

Anyone can reproduce the warehouse's research layer on their own machine. Every source is
downloaded from its original government endpoint into **your** `DATA_ROOT`, inventoried
(checksummed artifact registry), loaded into the data model, summarised by a mart, and
exported. Nothing reads a machine-specific path.

`docs/getting-started.md` loads everything with one command (`research-db build`). The commands below load
one source at a time.

```bash
# 1. Setup: Postgres 17 + PostGIS, then point the tool at it and at a data folder.
uv sync --extra ingest --extra spatial   # Excel and shapefile readers, needed by several loaders
export DATA_ROOT=~/opendiscourse-data            # your own folder; raw bytes are kept here
uv run research-db init-db                        # schemas + source inventory

# 2. Download -> inventory -> ingest (each command does all three; each is bounded).
uv run research-db sync-bill-text                 # GovInfo BILLS XML (large; see capacity preview)
uv run research-db load-senate-lda                # lobbying filings
uv run research-db load-irs-990                   # nonprofit filings
uv run research-db load-usaspending               # federal awards
uv run research-db load-govinfo-hearings --year 2024 --limit 25     # hearings (zero-auth)
uv run research-db load-govinfo-record --year 2024 --limit 2        # Congressional Record (zero-auth)

# 3. Derive: clause-sized bill text, then the marts.
uv run research-db chunk-bills --congress 119 --limit 500
DBT_ALLOW_EXPERIMENTAL_ADAPTERS=true dbt run --project-dir dbt --profiles-dir dbt

# 4. Look up or export evidence by OFFICIAL identifier (never a name).
uv run research-db find-dataset poverty county         # which data we hold on a subject, its table and its guide
uv run research-db member-report S000148              # one page: votes, bills, money, lobbying, district
uv run research-db law-dossier 111-148                 # one law: passage votes by party, lobbying, Code sections, rules
uv run research-db entity-profile --person bioguide:S000148
uv run research-db export person_evidence --id bioguide:S000148 --limit 1000 -o schumer.csv
uv run research-db export bill_clauses --where congress=119 --where bill_type=hr --where bill_number=1 -o hr1.csv
```

## Exportable relations

`uv run research-db export --help` lists them. All are read-only, allowlisted views; the CLI
never accepts SQL.

| Name | What it is | Filter / notes |
| --- | --- | --- |
| `person_evidence` | dated timeline per person (votes, sponsorships, committees, campaign finance, hearing roster, floor speeches) | needs `--id` (bioguide/fec), `--where domain=...` or `--limit` |
| `organization_evidence` | lobbying, 990 filings, federal awards per organization | `--id` (ein/uei/senate_lda_*), `--where domain=...` |
| `bill_clauses` | bill text in section-sized pieces | needs `--where congress=/bill_type=/bill_number=/version_code=` or `--limit` |
| `hearing_roster`, `floor_speeches`, `record_bill_references` | Congressional hearings and floor record | `--where` on reviewed columns |
| `measurements` | Census/BLS-style numeric facts | no filters |

Rules that always hold:

- Output goes to a **new** file; an existing file is never overwritten.
- A result larger than `--limit` (default 100,000; maximum 1,000,000) is an error, never a
  silent cut.
- Rows carry `source_artifact_id`, `canonical_url`, `reliability_tier` and `metric_version`, so
  every row traces to a retained primary-source file.
- A hearing roster entry means a member is *listed* on the record, not that they attended.
  Witnesses and speakers stay as printed; people join only by official BioGuide id.
- Big downloads (full-year Congressional Record is ~1.9 GB, full bill-text backfill ~1.3 GB of
  derived rows) need your explicit go-ahead; pilots are capped at about 50 MB.

## Windows and macOS

The checkout, ingest and export commands are plain Python (`uv run research-db ...`) and are tested on
Linux, Windows and macOS in CI (fast lane). Upstream helpers: `uv run research-db bootstrap-upstream` (needs `git`).
Linux-only, optional server operations: `scripts/ops/` (backup, restore drill, PostgreSQL tuning, systemd timers).
You need a PostgreSQL 17 + PostGIS server reachable by `DATABASE_URL`; CI also runs the database tests on Windows and macOS against a local PostgreSQL 17 + PostGIS (see `.github/workflows/test.yml`, job `portable-db`, for the exact install steps).

