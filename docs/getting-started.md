# Getting started

Clone the repository, start a database, run one command. It downloads from the official publishers,
keeps every downloaded file, loads the database, and builds the summary tables.

You need [git](https://git-scm.com), [uv](https://docs.astral.sh/uv/), and either Docker or your own
PostgreSQL 17 with PostGIS.

## 1. Clone and install

```bash
git clone https://github.com/cbwinslow/opendiscourse.git
cd opendiscourse
uv sync --extra ingest --extra spatial --extra marts
cp .env.example .env
```

## 2. Start a database

With Docker:

```bash
docker compose up -d --wait
```

The first start builds the database image, which takes a few minutes. `.env` already points at this database. If you keep the data
somewhere else (`OD_LAKE_ROOT`), create the folder `opendiscourse` there yourself first; Docker would make it
unwritable for you.

With your own PostgreSQL 17 + PostGIS server, set `DATABASE_URL` to an empty database there instead.

Downloads go to `./data-lake` in the checkout. For the larger profiles, point `DATA_ROOT` in `.env` at a
bigger disk first.

## 3. See what would load, then load it

```bash
uv run research-db build --list                   # sizes and missing keys; loads nothing
uv run research-db build                          # members, bills, votes, district maps
uv run research-db build --profile standard       # adds bill text, money, business, population, maps
uv run research-db build --profile full           # adds lobbying, hearings, floor debates, older bills
```

- **Stopping is safe.** Run the same command again and it skips what is finished.
- **Updating is the same command.** The newest year or Congress is loaded again once it is out of date.
- **One failure does not stop the rest.** Failed and skipped steps are listed at the end.
- **Just one subject:** `--only money`, `--only bills`. Whatever a step needs is added for you.

`--list` prints a rough size for every step. The full profile takes days, mostly because the publishers
limit how fast they can be asked. `inventory/build.yaml` is the whole list, in order, and says what this
command does not rebuild yet.

## 4. API keys

All are free, and only the steps marked `NEEDS` in `build --list` require one. Put them in `.env`:

| Key | Used for | Sign up |
|---|---|---|
| `CENSUS_API_KEY` | income, education, housing and other survey tables | <https://api.census.gov/data/key_signup.html> |
| `CONGRESS_API_KEY` | bills before 2003 | <https://api.congress.gov/sign-up/> |
| `FRED_API_KEY` | Federal Reserve economic series | <https://fred.stlouisfed.org/docs/api/api_key.html> |
| `LDA_API_KEY` | optional: much faster lobbying download | <https://lda.gov/api/register/> |
| `BLS_API_KEY` (or `BLS_TOKEN`) | optional: higher limits for inflation and jobs | <https://data.bls.gov/registrationEngine/> |

## 5. Look at the data

```bash
uv run research-db loaded                         # what is in the database
uv run research-db entity-profile --person bioguide:S000148
uv run research-db export --help                  # CSV and Parquet exports
```

## Next steps

- Each Congress loader in detail: `docs/download-congress.md`
- Exports and what the numbers do and do not mean: `docs/citizen-checkout.md`
- Adding a source: `docs/adding-a-provider.md`; proposing a change: `CONTRIBUTING.md`
- Running a permanent server: `README.md`. AI coding assistants: `AGENTS.md`.
