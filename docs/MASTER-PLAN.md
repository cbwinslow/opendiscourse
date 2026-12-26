# Master data plan (coverage-first)

Operator direction, 2026-12-19: stop building one small story at a time. Decide the whole target first, then
build it in large, planned waves. This file is the plan; `AGENTS.md` carries the rules; `docs/PROJECT-STATE.md`
carries progress. Facts marked **(unverified)** were not confirmed at the publisher and must be confirmed at the
capacity-preview step of the wave that uses them.

## 1. Audit of what exists (2026-12-19)

| Area | Held now | Gap against "every year, every congress" |
|---|---|---|
| Bills, actions, sponsors, subjects | 108th-119th, about 1.69 M bill rows (incl. state) | 93rd-107th. Congress.gov bill records start at the 93rd (1973) (archived coverage page, 2017; **unverified today**). GovInfo BILLSTATUS bulk starts at the 108th |
| Bill text | GovInfo BILLS 113th-119th | 101st-112th (Congress.gov full text starts 1989 (**unverified today**)); older text is page images only |
| Roll calls and member votes | Official Clerk/Senate XML 108th-119th; Voteview 1st-119th (113,553 rolls) | Official House/Senate XML 101st-107th **(unverified)**; Voteview already covers all |
| People, terms | 1789-present memberships (45,670) | Committee membership history, staff, executive branch, judges |
| FEC | Staged rows only (`stage.fec_row`); not promoted | Promotion to typed tables; cycles 1980-2026 **(unverified: FEC pages say "through 1980")** |
| Lobbying, disclosures, awards | LDA 100 filings, House FD 16,060 docs, awards 200 docs + district totals FY2021-25 | Full LDA history, Senate eFD, FARA, STOCK Act trades, USAspending FY2001+ |
| Boundaries | Only the 2024 (119th) congressional/state-legislative set | 1990s-2010s congressional (103rd-118th), 2000/2010/2020 tract/block group/block/ZCTA/PUMA/VTD, historical 1789-2012 districts |
| ACS | Packed bulk 2021-2024 (280 M rows); 2024 metric pack | 2009-2020 (5-year), 1-year series |
| Business, jobs, tax, CVAP | CBP districts 2023, LODES Alabama 2022, IRS SOI 118th, CVAP 2018-2023 | CBP 1986-2023 (county/ZIP/state, all years), LODES all states 2002-2022, SOI other years, CVAP earlier |
| Courts | 60 CourtListener clusters | Bulk opinions, dockets, citations, judges |
| States | OpenStates dump registered (stuck load, one failing query) | Promotion into `core`/`fact`; LegiScan (licence) |

Size today: Postgres 564 GB (stage 398 GB, fact 128 GB, core 36 GB), lake 293 GB, 1.3 TB free of 2.9 TB.
Space is large, not unlimited; the plan budgets it (section 5).

**What went wrong so far, plainly.** Stories were chosen by "next dependency", so breadth came in thin slices and the
per-district summary table was built from whatever single year was loaded. The fact tables do keep several years
(CVAP, USAspending 2021-25, ACS 2021-24); the summary table is a convenience view, not the store. The real defect
is process: no source was ever planned for its full history up front.

## 2. Mindset (the rules behind the rules)

1. **Source-first, full history.** For each source, load every vintage, congress, cycle and entity the publisher
   offers. A source is not "done" until its charter (section 3) says coverage is complete or names the publisher limit.
2. **Facts are time-keyed; marts are views.** Fact tables always carry the vintage/period and the geography
   vintage. Marts take a period parameter and never decide what is stored.
3. **One link model** (section 4). New data must join through existing keys; a new key needs an ADR.
4. **Reuse before write.** Wrap the publisher's own bulk files or a maintained library behind a Connector. Weigh at
   least two options in writing for any design that is hard to undo (ADR template: options, pros, cons, downstream effects).
5. **Everything reproducible by a stranger.** `bootstrap` profiles recreate the database and data from public
   endpoints on any machine. No machine paths. The operator's server copy is a shortcut only.
6. **Everything observable.** Every command runs through the command center (section 7): one ledger of runs,
   spans, errors, durations and anomalies.
7. **Plan, then batch.** Research and charter first (one document per wave), then build the wave's sources in
   parallel where files do not overlap, then verify against the publisher, then record.
8. **Honesty rules unchanged.** No fabricated data; unverified stays labelled; no news product;
   no name-matching of people; no opaque scores or verdict labels.

## 3. Dataset charter (one per source, written before code)

`inventory/charters/<source>.yaml`, fields: `coverage` (every vintage the publisher offers, and its stated limits),
`grain`, `keys` (how rows link, section 4), `entities`, `size_estimate` (verified at preview), `licence_terms`,
`storage_tier` (section 5), `ingest` (connector, endpoint, retry, resume), `refresh` (cadence, how freshness is
detected), `verification` (publisher totals to reconcile), `reporting_uses`, `risks`. Template: `inventory/charters/_template.yaml`.
The existing `contracts/`, `fields/` and `dataset-roadmap.yaml` stay; the charter is the planning layer above them.

## 4. Link model (how everything joins)

| Entity | Key | Notes |
|---|---|---|
| Person (federal) | BioGuide; also FEC id, ICPSR (Voteview), LIS, GovTrack, OpenSecrets | Crosswalk from `unitedstates/congress-legislators` (current and historical). Never by name |
| Organisation | EIN, UEI, LDA registrant/client id, FEC committee id | Only by id |
| Geography | GEOID plus **boundary vintage**; `geography_crosswalk` with weights | Every vintage loaded; interpolation weights from Census relationship files, optionally NHGIS |
| Time | congress + session, calendar year, fiscal year, election cycle | A `period` dimension shared by all facts |
| Legislation | congress + type + number; law numbers; US Code citations | |
| Document | `core.document` (typed, chunked, full-text indexed) | Text-heavy sources land here |
| Event | roll call, hearing, filing, award, case | Each links to people/orgs/geography/bill where the publisher states it |

## 5. Storage tiers and capacity

- **Hot (Postgres `core`/`fact`):** typed, indexed, researcher contract. Everything under about 100 M rows or queried by joins.
- **Warm (Postgres `stage` + retained files in `DATA_ROOT`):** provenance copy, rebuildable.
- **Cold tier (NOT adopted; operator chose one database, see ADR 0007 amendment; only if a measured need appears):** very large append-only
  bulk (ACS packed series for old years, FEC individual contributions, LODES, CBP detail, CourtListener text). A
  view or foreign table exposes it next to hot data. Decision and alternatives: ADR 0007.
- **Budget:** keep at least 300 GB free on the data volume; preview must show free space after load. At today's usage
  that leaves about 1 TB of headroom. Compression/tiering is the first response to pressure, deletion of evidence never (one opt-in exception, not built yet, is in `docs/adr/0015-optional-release-of-downloaded-files.md`).
- **Estimates (unverified, confirm at preview):** ACS 2009-2020 packed about 300-400 GB raw if all tables; FEC 1980-2026
  about 60-100 GB; LODES all states and years about 150-250 GB; CourtListener bulk several hundred GB; USAspending
  full archive several hundred GB. These drive the cold tier decision.

## 6. Waves (order, contents, why)

Waves run in order only where a dependency says so; sources inside a wave are built together.

**Wave 0, foundations (before any bulk load).** Operating contract rewrite (done in this change); command center
and run ledger (section 7); `inventory/charters/`; storage-tier ADR and a Parquet/DuckDB cold-tier Connector
base (extends existing 9D); bootstrap profiles (`minimal`, `standard`, `full`) with size previews; `fetch
--source X --all-vintages` as the one entry point over Connectors; fix the three known defects (corrupt B17009/B25005
files, stuck OpenStates run, `markets` registration).

**Wave 1, geography spine, all vintages.** TIGER/Line congressional districts for every Congress the Census publishes
(103rd onward **(unverified: confirm earliest TIGER CD file)**), state legislative districts all vintages, 2000/2010/2020
tract, block group, block, ZCTA, PUMA, VTD, county, place, school district; Lewis/UCLA historical district shapes
1789-2012 **(licence unverified)**; Census relationship and block-equivalency files for crosswalks. Result: any fact can
be placed in any congress's district with stated weights. Unblocks IRS SOI 113th-118th, FEC by district, history.

**Wave 2, legislative history, every congress.** Bills 93rd-107th (Congress.gov API/bulk, `unitedstates/congress`
historical), BILLSTATUS 108th+ (done), bill text 101st+ (Congress.gov/GovInfo), public laws, Statutes at Large, US
Code, official votes 101st+ plus Voteview (done), committees and membership history all congresses, amendments,
nominations, treaties, Congressional Record (GovInfo, 1994+ digital), hearings (CHRG), committee reports (CRPT),
documents (CDOC), CRS reports, CBO (done), GAO reports/CPF/CDS, Federal Register, eCFR, Regulations.gov, OIRA.

**Wave 3, people and organisations.** Historical legislators, executive officials, judges (FJC + CourtListener),
identifier crosswalks (BioGuide, FEC, ICPSR, LIS, OpenSecrets, GovTrack), organisation spine (EIN, UEI, LDA, FEC committee).

**Wave 4, money and influence (person/org joins gated by `person_join` and `identitygate`).** FEC bulk every cycle
(`cm cn ccl indiv pas2 oth oppexp` and independent expenditures) promoted to typed tables; LDA lobbying full history
(filings, activities, contributions); House/Senate financial disclosures and STOCK Act transactions (disclosed ranges,
never midpoints); FARA; USAspending FY2001+ (agency/recipient/district/place, award and sub-award level) via bulk
archives; SAM/FPDS; IRS 990 e-file 2010+ (public AWS bucket **(unverified)**); earmarks. DIME is optional and needs
a data use agreement, so it waits for the operator.

**Wave 5, elections.** MEDSL president/Senate/House/state results and precinct returns, OpenElections, VEST, EAC EAVS
2004+, state legislative results; join to geography by vintage.

**Wave 6, society and economy, all years.** ACS 5-year 2009-2024 (all tables, packed) and 1-year; decennial
1990/2000/2010/2020; CBP 1986-2023 all geographies; nonemployer; QWI; LODES all states 2002-2022; LAUS, QCEW, BEA
regional, CPI; IRS SOI (district, county, ZIP, migration) all years; CVAP 2009+; PUMS; HMDA, FHFA, HUD CHAS; CDC
PLACES/WONDER; FBI UCR/NIBRS; ED CRDC/CCD; FCC BDC; EPA ECHO/TRI/AQS; EIA; FDIC; FEMA; NHTSA FARS; SBA; SBIR;
USDA; USPTO. Each is its own charter; most are small once the geography spine exists.

**Wave 7, states and local.** OpenStates dump promoted into `core`/`fact` (all states); LegiScan bulk only after the
licence is read and approved; state campaign finance; local bodies.

**Wave 8, courts.** CourtListener bulk (opinions, dockets, citations, judges), Supreme Court Database, FJC.

Excluded by standing rule: news product, opaque scores.

## 7. Command center (observability track, built in Wave 0, used by all)

Existing: `ingest.run_event`, `research-db run-report`, `IngestionRun`. Gap: only Connector runs are tracked.
Target: every `research-db` command, script and scheduled job goes through one wrapper that records command,
arguments (secrets redacted), who/where, start/end, exit status, nested spans (a call stack: command, connector
stage, provider call, SQL batch), row counts, bytes, retries, and the exception text and traceback on failure.
Surfaces: `research-db runs list|show|tail|errors|slowest|anomalies` and a static HTML status report. Anomaly flags:
duration over a rolling baseline, row count outside the usual band, repeated failure, stale source versus its
refresh cadence. Alert hook (file/log first, email/webhook later). Reuses the telemetry schema; adds a `ingest.span` table.

**Status (2026-12-20):** built — `ingest.command_run`/`ingest.span` with `runs list|errors|slowest|show|anomalies|status|alert|prune`,
`od-command-monitor.timer` installed and enabled on the server running alert, status and prune daily, and automatic
SQL-batch spans (`executemany`, `COPY`, single statements over 1,000 rows), and optional JSON webhook delivery for
alert changes. Still open: email alert delivery.
**Next stages (2026-12-25):** ADR 0013 lists them: Dagster as scheduler, OpenTelemetry under the spans, live progress, release checks, one screen.

## 8. Reporting and research tools (after the data, but designed now)

Parameterised marts by period and geography vintage; saved report templates (district profile, member profile,
bill timeline, money-to-vote timeline, organisation profile); `research-db export` to CSV/Parquet/DuckDB file;
read-only API via PostgREST (already chosen); MCP tools for agents. Derived metrics carry versions and a reliability
tier. Reports show timelines and both sides, never verdict labels.

## 9. Maintenance

Each charter names a refresh cadence. A scheduler runs `refresh --due` command (planned; today timers run `refresh-congress`, `refresh-openstates` and `plan-due`) which compares remote checksums,
manifests or "last modified" against the registry, downloads only changes, appends artifact versions (never
overwrites evidence), and reports through the command center. A freshness report lists sources past their cadence.

## 10. Execution protocol per wave

1. Research and charters for every source in the wave (publisher docs, licence, coverage, size, keys), one PR.
2. Capacity preview for the wave in one table; inside the standing approval (see `AGENTS.md`) it proceeds, outside it the operator is asked once for the whole wave.
3. Build all Connectors in the wave (parallel where files do not overlap), tests with failure/idempotency/resume cases.
4. Load all vintages; verify against publisher totals; record counts.
5. Docs sweep, PROJECT-STATE, roadmap rows, charters set to `complete` or to the stated publisher limit.
6. Reports and marts for the wave.
