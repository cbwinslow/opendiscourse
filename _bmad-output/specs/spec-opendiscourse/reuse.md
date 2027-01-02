# Reuse catalog

Search for a maintained project before writing acquisition, parse, orchestrate,
search, or export code. Wrap behind provenance.

| Upstream | Decision |
|---|---|
| `unitedstates/congress` | Wrap as vote/bill producer (`vendor/unitedstates-congress`) |
| `unitedstates/congress-legislators` | Identity crosswalk (downloaded over HTTPS by `load-legislators`; no local clone). Same repo is the source for current committee/subcommittee membership YAML (`committee-membership-current.yaml`); wrap that next, do not scrape Clerk HTML. |
| `govtrack/misconduct` | ADOPTED (2026-12-26, operator-approved CC0-1.0 public-domain dataset): Congressional ethics investigations, censures, expulsions, and convictions (1789–present), keyed by GovTrack ID. Wrapped by `ingestion/misconduct.py` (`load-misconduct`) with raw YAML retained and every field preserved. |
| Voteview / DW-NOMINATE (UCLA) | Wrap the three current official exports: `HSall_members.csv`, `HSall_rollcalls.json`, and `HSall_parties.csv`; join people on ICPSR. Do not replace Clerk/Senate.gov votes, download `HSall_votes.csv`, or run the obsolete `unitedstates/congress` Voteview task. |
| BICAM (MIT, *Scientific Data* 2025) | Academic bulk Congress.gov/GovInfo ingest (`bicam.net`, `bicam-data/bicam`). Use as schema/methods literature and a completeness check, not as our system of record. |
| CBO cost estimates | Retained GovInfo BILLSTATUS XML carries `cboCostEstimates` (`pubDate`, `title`, `url`, `description`), promoted with bill/artifact/member/ordinal evidence. A scripted fetch of cbo.gov/cost-estimates/xml returned HTTP 403 (2026-09-22). |
| OpenStates / Plural dumps | Isolated DB + FDW `openstates_source`; OCD language in `core`, not Django dump schema |
| `pyopenstates` | Evaluate for API v3 incremental after dump promote |
| U.S. Census Bureau Data API MCP | Official agent-facing Census metadata/query tool. Use for Claude/Codex exploration and source verification; production acquisition still follows Connector + retained official bytes. Do not make the MCP's local database a warehouse authority. |
| `openstates-core` | Model reference; do not clone internal schema |
| Federal Reserve Board releases | 2026-12-25: read with Python's own XML parser. General SDMX readers such as `sdmx1` were not tried: the files use a schema of the Board's own, one layout serves all 18 releases, and 100 lines read them without holding a release in memory |
| Treasury Fiscal Data | 2026-12-25: read with `httpx`. A GitHub search found three small Python projects, none with a star; they wrap single requests and do not load tables. The Treasury's own catalogue supplies the columns, so little code is ours |
| BLS bulk files | 2026-12-26: read with `httpx` and DuckDB. Found by a GitHub search: `BLSloadR` (R, 4 stars) and loaders for single surveys (`palewire/cpi`, Data Commons). None loads all surveys or proves what it stored |
| U.S. BEA `beaapi` | Preferred optional adapter to evaluate before a custom BEA client; official BEA GitHub project, keep its cache under DATA_ROOT or disable it 2026-12-25: not needed for the national accounts; BEA's complete text files hold every series without a key, and the shared statistics loader reads them |
| `usaspending-orm` | Strong adapter candidate before custom USAspending pagination/model code; smoke-test it behind the provider boundary and retain OpenDiscourse evidence/keys |
| FEC bulk files (cm, cn, ccl, indiv, pas2, oth, oppexp) | Wrap official cycle zips; typed grains in `resolved-questions.md`. Do not promote `stage.fec_row` jsonb. Evaluate `fec-gov-postgres` as a loader reference, not a schema to copy |
| MIT Election Lab / OpenElections | Evaluate when Epic 7 opens |
| Census relationship files, block equivalency files | Wrap for `geography_crosswalk` / `division_boundary` (Epic 10) |
| `jamaps/lehd`, Urban Institute `lodes-data-downloads` | Reference/evaluate only for LODES file conventions and aggregation ideas. Do not pre-approve as production dependencies; verify maintenance and official Version-8 coverage when Story 10.10 starts. |
| LEHD LODES, IRS SOI, CVAP, FCC BDC, GAO CPF/CDS, HMDA, CDC PLACES, NCES CCD/CRDC | Candidates per `inventory/dataset-roadmap.yaml`; verify at the publisher, use official files |
| Redistricting Data Hub | Comparison/validation source for election and boundary data, not a system of record |
| IPUMS NHGIS crosswalks | Optional weights; evaluate before hand-rolling interpolation |
| dlt | Removed 2026-12-24 as unused. May be used for a new paged web feed, REST → `stage` only (ADR 0013); not for existing loaders or bulk files |
| dbt | Marts |
| PostgREST | Read-only `api.*` |
| DuckDB | Sidecar + Parquet |
| pgvector | Documents only; keep `real[]` until kNN story + ADR; extension already on 5434 |
| Dagster | **Adopted 2026-12-25 (ADR 0013)**, optional extra `orchestration`: assets generated from `inventory/build.yaml`; watch-only first, later the scheduler |
| systemd user timers | **Interim (2027-01-02)** for `refresh-congress` and `refresh-sources`: already on the server, no new service; replaced when Dagster starts loads (ADR 0013, stage 5) |
| Prefect | Not used: Dagster does this job, and one orchestrator is enough (ADR 0013) |
| Meltano/Singer | Not the foundation |
| `censusdis` | Optional convenience; not required (license) |
| Serena, Context7, GitHub MCP | Agent retrieval; not authority |
| `pygris`, `datamade/census` | EVALUATE in Epic 10 before custom TIGER/Census API convenience code. `pygris` directly supports CD/SLD/PUMA/tract/block/BG TIGER access through 2024; it may assist discovery/parsing but cannot hide the official ZIP URL/bytes. `datamade/census` is an optional API client, not a reason to replace retained ACS bulk files. |
| Loaders for the 2010 and 2020 census summary files | None found: four searches of GitHub on 2026-12-24 ("census dhc 2020 postgres", "decennial census summary file 1 loader" and two more) returned nothing. Own reader (`ingestion/decennial_areas.py`) on DuckDB for the text files; table names, sizes and labels come from Census's own lists. |
| `fredapi` | Optional extra `fred`; our FRED client stays |
| LDA.gov API (lobbying) | Candidate, gate `later`: official REST API; verify limits and licence before use |
| federalregister.gov API | ADOPTED 2026-12-29 for document records (`providers/federal_register.py`, plain httpx: one listing address, no client library needed); full text will use GovInfo bulk files |
| USLM (Statutes at Large, public laws) | OWN READER 2026-12-29 (`ingestion/law_text.py`, standard XML reader): a GitHub search found no maintained reader; `unitedstates/legisworks-historical-statutes` has metadata and PDFs to volume 64 only |
| U.S. Code readers | OWN READER 2026-12-29 (`ingestion/usc_text.py`): on GitHub `unitedstates/uscode` was last changed in 2014, and `nickvido/us-code`, `publicdocs/uscode` and `divegeek/uscode` publish converted text, not a reader to wrap |
| `pyCFR` | NOT USED 2026-12-29: the CFR loader needs only the shared download and the standard XML reader (`ingestion/cfr_text.py`); not evaluated further |
| USAspending, SAM.gov, Regulations.gov, eCFR, CourtListener | Candidates, gate `later`: use the publisher's own bulk files or API; not scheduled |
| House Clerk and Senate eFD financial disclosures | Official sources are canonical; store disclosed ranges, never a midpoint. House trades link by seat and dated terms (approved 2026-12-22); Senate not started |
| `pdfplumber` | ADOPTED for House trade reports: pure Python, found 354 of 354 trades in 27 sample reports; `pypdf` found 328 |
| `xlrd` 2 | ADOPTED for old `.xls` workbooks (IRS migration 1993-2004): BSD licence, pure Python, reads only `.xls`; `openpyxl` cannot open that format. Also reads the FEC's election workbooks of 2002-2014; the official workbooks replace MIT Election Lab (not a government source) |
| Election Administration and Voting Survey (EAC) | No maintained reader found (GitHub code search, 2026-12-24); own reader over the official CSV and Excel files with `openpyxl` and `xlrd` |
| `congress-trading-pipeline`, PoliTracker, Quantgress, `us-congress-stock-transactions-retrieval`, `pyCFR` | `DMulajkar/Quantgress` (MIT) ADOPTED as reference for Senate eFD pure-HTTP session/CSRF/bounce/pagination flow in `providers/senate_efd.py` (`load-senate-trades`, 2026-12-26), extended to keep `#`, `Comment`, raw HTML evidence, and `raw_record` JSONB with zero extra HTML dependencies. Others remain candidates. |
| Pandera | Adopt when the first loader needs frame validation before promotion |
| Parquet/DuckDB "normalized lake" | Benchmark story planned (size); if it wins, a derived rebuildable layer, never the authority (ADR-0004) |
| `pyfixest` (MIT, active), `differences` (GPL-3.0) | NOT USED 2026-12-31 for `studykit.py`: the difference of two groups' mean changes needs only `numpy`. Take `pyfixest` when a study needs a regression with fixed effects. Judged from their descriptions, not run |
| Data.gov | Discovery only; ingest from the publisher's endpoint |
| DCAT-US dataset lists (`data.json`) | OWN READER 2026-12-31 (`scripts/search_catalogs.py`, standard library): one JSON download for each publisher and a word search. The database table `catalog.published_dataset` uses the same reader. Looked at on 2026-12-31 and not used: `GSA/datagov-harvester` (maintained, public domain) is a web service with its own database, OpenSearch and Cloud Foundry clients, and `GSA/ckanext-datajson` needs a CKAN server; a list is one JSON file, so either costs more than it saves |

## Adopted for storage

| Project | What it provides | Decision |
|---|---|---|
| [TimescaleDB](https://github.com/timescale/timescaledb) 2.32.3 | Column compression inside PostgreSQL. | Optional (ADR 0010). `repositories/compression.py` is the only code that calls it; tables stay ordinary without it. Compression is under the Timescale License: free to self-host, not open source by the usual definition. |

## Census area tables before 2021 (2026-12-25)

[census-postgres](https://github.com/censusreporter/census-postgres) and
[census-postgres-scripts](https://github.com/censusreporter/census-postgres-scripts) (Census Reporter, MIT) load the same sequence files. Judged from their descriptions and file lists: they
generate one set of tables per release and download on their own. Not adopted, because we need one layout for every year, kept files and a proof of every value. No code taken.
