# Dataset guides

One guide per subject: what a row is, how to load and join it, its traps and gaps, and an example that was run on the live database.

Not sure where to look? `uv run research-db find-dataset poverty county` names the datasets, tables and guides that hold every word you give.

**People and laws**

| Guide | About |
|---|---|
| [Congress](congress.md) | Members, bills, votes and committees |
| [Congressional misconduct](govtrack.misconduct.md) | Ethics investigations, censures, expulsions and convictions since 1789 |
| [Texts](legislative-documents.md) | Bill text, laws, reports, hearings, floor debates, court cases |
| [Election results](fec.election_results.md) | Votes for every candidate for President, Senate and House since 2002 |
| [State legislatures](openstates.md) | Bills, votes and legislators of the states |
| [New York City Council](local.nyc_council.md) | Bills and local laws since 1998 |
| [Presidents and vice presidents](executives.md) | Every term since 1789 |

**Money and influence**

| Guide | About |
|---|---|
| [Campaign finance](fec.campaign_finance.md) | What campaigns raised and spent, and PAC money, since 1980 |
| [Individual contributions](fec.individual_contributions.md) | Itemized donations to federal committees since 1980 |
| [Lobbying](senate.lda_lobbying.md) | Who lobbied, for whom, on what, since 1999 |
| [Federal Register](federalregister.documents.md) | Rules, proposed rules, notices and presidential documents since 1994, with agencies and the regulations they change |
| [Laws as passed](govinfo.laws.md) | The text of every federal law since 1789, its sections, and the code sections and bills it names |
| [U.S. Code](uscode.md) | What federal law says now, after each recent law, and in every year since 1994 |
| [Code of Federal Regulations](govinfo.cfr.md) | The text of every federal rule in each yearly edition since 1996, and when each section changed |
| [Foreign lobbying (DOJ FARA)](doj.fara.md) | Foreign agents, principals, short-form individuals and filed PDFs |
| [CBO Open Data (`cbo.open_data`)](cbo.open_data.md) | All 13 CBO budget, spending-account (`tin`), revenue, tax, and economic projection datasets (83 CSVs) |
| [House disclosures and trades](disclosures.financial.md) | Stock trades reported by House members |
| [Senate stock trades](disclosures.senate_trades.md) | Periodic transaction reports from efdsearch.senate.gov (2012-present) |
| [Federal awards](usaspending.awards.md) | Contracts, grants, loans and payments since 2007 |
| [Organizations](organizations.md) | Companies, nonprofits and lobbying clients, and how they connect |

**Places and people who live there**

| Guide | About |
|---|---|
| [Districts](districts.md) | Maps since 1789, and people, jobs and taxes by district |
| [National statistics for places](national-statistics.md) | Poverty, health insurance, building permits, house prices, regional economy, government finances, population by age, voting survey, jobs and wages, income on tax returns, moves between counties, election offices |
| [CDC PLACES health outcomes](cdc.places.md) | Local chronic disease, mental health, disability and prevention rates by county, place, tract and ZCTA |
| [CDC NCHS mortality & life expectancy](cdc.mortality.md) | Leading causes of death, weekly deaths by cause and census-tract life expectancy |
| [EPA ECHO environmental facilities](epa.echo.md) | Regulated air, water, waste, toxic-release and greenhouse-gas facilities, inspections and penalties |
| [FBI Crime Data Explorer](fbi.crime.md) | Law-enforcement agencies and monthly state crime rates, clearances and counts (1985-2025) |
| [EPA enforcement cases](epa.cases.md) | Federal environmental enforcement cases, defendants, penalties and linked facilities |
| [EPA SDWA drinking water](epa.sdwa.md) | Public water systems, lead/copper tests, site visits, violations and enforcement actions |
| [EPA TRI toxic releases](epa.tri.md) | Toxics Release Inventory Basic Plus chemical releases, waste management and transfers (1987-present) |
| [Prices, jobs, wages and injuries](bls.time_series.md) | Every BLS series: consumer and producer prices, employment, pay, benefits, productivity, workplace injuries, time use |
| [The Treasury's own figures](treasury.fiscal_data.md) | Federal debt by the day, receipts and spending, auctions, interest cost, trust funds, exchange rates |
| [Economic series and businesses](economy.md) | FRED and BLS series, businesses by county |
| [2000, 2010 and 2020 census counts](census.decennial.md) | Every table of the 2000, 2010 and 2020 censuses for every area down to the block |
| [Census area tables](census.acs_5_bulk.md) | Every Census survey table for every published area |
| [Census survey records](census.acs_housing_archive.md) | One row per surveyed home or person |
| [American Housing Survey](census.american_housing_survey.md) | Condition and cost of homes, 1973-2023 |

**Joining them.** People: BioGuide number. Organizations: official numbers in `core.organization_identifier`. Places: `core.geography.geoid`, or the state and county FIPS codes in
the national statistics tables. Bills: Congress, type and number, or `bill_id`. Never by name. See the
[join map](joins.md) for measured coverage, district boundary vintages and missing links.

Related: the [source registry](../../inventory/sources.yaml), [field lists](../../inventory/fields/), [source charters](../../inventory/charters/),
[data checks](../../inventory/checks.yaml), [load order](../../inventory/build.yaml), the
[budget, spending & discovery architecture](../research/2026-12-28-budget-spending-and-discovery.md), and the
[Data.gov Catalog API v4 scanner](../../scripts/discover_datagov.py).

**Finding a dataset we do not hold.** [`scripts/search_catalogs.py`](../../scripts/search_catalogs.py) saves the dataset lists that federal agencies publish and searches every title,
description and keyword in them, without a key: `python3 scripts/search_catalogs.py fetch`, then `python3 scripts/search_catalogs.py search medicaid enrollment --key state`.
`uv run research-db load-dataset-lists` stores the same lists in `catalog.published_dataset`, with what is new, changed or removed since the last load; `uv run research-db find-dataset --published medicaid enrollment` searches them.
A match is a lead: confirm size, years, keys and licence at the publisher and write a charter before loading.
