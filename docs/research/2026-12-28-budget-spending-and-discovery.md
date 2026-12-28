# Budget, Spending & Government Data Discovery Architecture (2026-12-28)

This document records:
1. The **verified live inventory** of budget, spending, financial, and related tables in `opendiscourse`.
2. The **link architecture** connecting federal/state/local budgets and line items to politicians, bills, votes, and district outcomes.
3. The **next official free datasets** to add (CBO Open Data, OMB Public Budget Database, CPF/CDS earmarks, GAO reports/recommendations, and legislative amendment details).
4. The **Data.gov Catalog API v4 discovery finding** and the reusable [`scripts/discover_datagov.py`](../../scripts/discover_datagov.py) scanner.

---

## 1. Verified Live Budget & Spending Coverage (2026-12-28)

Measured directly against PostgreSQL 17 (`postgresql:///opendiscourse?port=5434`, Alembic head `f3c8d1e5b726`):

| Table / Schema | Verified Rows | Coverage / Notes |
|---|---:|---|
| `fact.federal_award_year` | **189,718,297** | Partitioned USAspending federal awards (2007–2030 partitions) |
| `fact.award_district_total` | **94,304** | USAspending totals by congressional district, **2008–2026** (19 fiscal years) |
| `treasury.*` (`treasury.published_table`) | **186 tables** | U.S. Treasury Fiscal Data (debt, receipts, spending, trust funds, auctions, interest rates, cash balance) |
| `fact.government_finance_item` | **21,256,693** | Census Annual Survey of State & Local Government Finances |
| `fact.finance_history` | **1,702,111** | Census Historical Government Finances archive (**1967–2012**) |
| `fact.school_finance` | **487,470** | Census Annual Survey of School System Finances |
| `core.bill_cbo_cost_estimate` | **17,767** | CBO cost estimates extracted from GovInfo `BILLSTATUS` XML |
| `fact.epa_tri_record` | **523,578** | EPA TRI Basic Plus (**2025** loaded; 1987–2024 backfill queued) |
| `fact.doj_fara_registrant` / `foreign_principal` / `short_form` / `document` | **7,117 / 17,822 / 44,836 / 155,383** | **225,158** total DOJ FARA rows (`15` shifted rows preserved verbatim in `raw_record`) |
| `core.amendment_action` / `amendment_cosponsor` / `amendment_text` | **0 / 0 / 0** | Confirmed gap (68,314 `core.bill_amendment` rows exist without child actions/cosponsors/text) |

---

## 2. How Spending & Budgets Link to Politicians, Bills, and Outcomes

OpenDiscourse joins strictly on **official identifiers** (never name matching):

```text
Politician (BioGuide ID / OpenStates ID)
  ├── Sponsors / Votes on Bill (bill_id: appropriations bills & amendments)
  │     └── CBO Cost Estimate (core.bill_cbo_cost_estimate)
  ├── Member-Requested Earmarks (CPF / CDS -> bill_id + member + recipient) [planned]
  └── Committees / Jurisdiction
        └── Budget Account / Agency / Bureau / TAS (OMB Public Budget Database & US-CBO/cbo-data) [planned]
              └── USAspending Award (fact.federal_award_year, 189.7M rows)
                    └── Geography (Congressional District / County / ZIP / Tract)
                          ├── fact.award_district_total (2008–2026)
                          ├── fact.government_finance_item & fact.school_finance
                          └── Census / BLS / CDC / EPA Outcomes (core.geography_boundary: 785,611 shapes)
```

---

## 3. Priority Free Official Datasets to Add Next

| Dataset | Source (Free / Official) | Why It Matters |
|---|---|---|
| **CBO Open Data (`cbo.open_data`)** | GitHub [`US-CBO/cbo-data`](https://github.com/US-CBO/cbo-data) (`catalog.json`, 13 standardized CSV datasets, updated 2026-11-09) | Includes **`spending_detail`** (~2,000 named federal budget accounts per fiscal year), `revenue_detail`, `historical_budget`, `ten_year_budget`, `long_term_budget`, `trust_fund`, `economic_projections`, `demographic`, `tax_parameters`. Bypasses HTTP 403 on CBO's legacy XML index. |
| **OMB Public Budget Database** | GovInfo `BUDGET` annual packages & White House supplemental CSV/XLSX (`BUDAUTH` back to 1976, `OUTLAYS` back to 1962, `RECEIPTS`) | Official line-item federal ledger keyed by Agency, Bureau, Account, Subfunction, BEA category (Discretionary/Mandatory), Grant/Non-grant, On/Off-budget. |
| **Appropriations Earmarks (CPF / CDS)** | GAO "Tracking the Funds", House/Senate Appropriations subcommittee tables, public watchdog aggregates (e.g., NTUF) | Direct link from individual member to specific local project, dollar amount, recipient, and appropriations bill. |
| **GAO Reports & Recommendations** | GovInfo API (`GAOREPORTS`, free `api.data.gov` key) + GAO Duplication & Cost Savings CSV/XLSX | Measures **results**: open/closed watchdog recommendations, waste/duplication findings, and estimated cost savings. |
| **Amendment Actions, Cosponsors & Text** | Built-in `research-db sync-executive-business amendment --congress 97..107` + Congress.gov API wiring for 108–119 | Captures line-item changes lawmakers attempt to insert into legislation and budgets. |

---

## 4. Data.gov Discovery Infrastructure (CKAN Retirement -> Catalog API v4)

Live testing on 2026-12-28 confirmed:
- **Legacy CKAN API is shut down:** `https://catalog.data.gov/api/3/action/package_search` returns **HTTP `404 Not Found`**. Older CKAN-based Data.gov MCP servers (`ondata/ckan-mcp-server`, `melaodoidao/datagov-mcp-server`) do not work against U.S. Data.gov.
- **Replacement Catalog API v4 works live:** `https://api.gsa.gov/technology/datagov/v4/search`
  - Uses cursor pagination (`after`) instead of `start`/`rows`.
  - Uses free `api.data.gov` authentication via `X-Api-Key` (`DEMO_KEY` works for light testing; `GOVINFO_API_KEY` / `CONGRESS_API_KEY` / `FEC_API_KEY` share the same free gateway).
  - Returns OpenSearch-backed results across federal, state, and local open data catalogs.

### Reusable Scanner: `scripts/discover_datagov.py`

Standard-library Python CLI (no paid APIs, no extra dependencies, never prints API keys):

```bash
# Scan budget & spending presets and write a Markdown report
python3 scripts/discover_datagov.py --scan budget --scan spending --per-page 10 --out docs/research/datagov-budget-scan.md

# Custom query as JSON for agent ingestion
python3 scripts/discover_datagov.py -q "community project funding" -q "OMB budget authority" --json
```

It automatically flags likely OpenDiscourse join keys (`fips`, `state`, `county`, `zip_zcta`, `census_tract`, `congressional_district`, `bioguide`, `uei_duns`, `ein`, `cik`, `naics`, `tas_account`, `agency`) and distribution formats (`csv`, `json`, `parquet`, `xml`, `zip`, `xlsx`, `geojson`, `api`, `pdf`).

---

## 5. Known Visibility Limits

- **Works reliably:** Public JSON/REST APIs (`api.gsa.gov`, `api.govinfo.gov`, `api.congress.gov`, `api.usaspending.gov`, `api.fiscaldata.treasury.gov`), official GitHub repos (`US-CBO/cbo-data`), and direct bulk CSV/ZIP downloads.
- **Blocked (do not bypass):** Sites behind anti-bot WAF gates (`hud.chas` AWS WAF) or scripted-fetch blocks (CBO's legacy XML index HTTP 403).
