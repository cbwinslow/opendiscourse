# Dataset candidates by topic — DRAFT for operator review (2026-10-05)

Status: discussion draft. Nothing here is approved, downloaded, or loaded.
Every row must be verified at its official endpoint (URL, licence, size, coverage)
before it becomes a Connector. "Have" = already in `inventory/sources.yaml`.
Census catalog families are in `2026-10-05-census-catalog-draft-decisions.csv`.

## Person-level Census microdata (measured 2026-10-05 from retained ZIPs)

| Product | Records | CSV size | Retained ZIP | Staging table at current JSONB form (x2.3) |
|---|---|---|---|---|
| ACS PUMS 1-year, person | 919 files | 92 GB | 21 GB | ~212 GB |
| ACS PUMS 1-year, housing | 919 | 37 GB | 9 GB | ~84 GB |
| ACS PUMS 5-year, person | 896 | 396 GB | 74 GB | ~911 GB |
| ACS PUMS 5-year, housing | 896 | 155 GB | 31 GB | ~358 GB |
| AHS (all) | 238 files | ~2 GB | ~2 GB | small |
| **Total** | | **~680 GB** | **128 GB on disk** | **~1.56 TB** |

Loaded so far: 153 M rows, ~122 GB of CSV, 285 GB in the database.

## Immigration / migration
| Dataset | Owner | Gives | Have? |
|---|---|---|---|
| ACS migration flows, ACS nativity/citizenship/place-of-birth tables | Census | county-to-county moves, foreign-born by demographics | catalog only |
| DHS Yearbook of Immigration Statistics / OHSS tables | DHS | green cards, naturalizations, refugees, asylum, enforcement | no |
| CBP border encounters, ICE detention/removals | DHS | encounters/apprehensions by month, nationality | no |
| EOIR immigration court adjudication statistics | DOJ | case outcomes | no |
| State Dept visa issuance statistics | State | visas by type, country | no |
| IRS SOI county-to-county migration | IRS | migration with income | no |
| Population Estimates components of change | Census | net domestic/international migration | have (PEP) |

## Welfare, benefits, program recipients
| Dataset | Owner | Gives | Have? |
|---|---|---|---|
| SIPP (modern panels) | Census | program participation by demographics, income, kids | catalog only |
| CPS ASEC | Census | income, benefits, poverty by demographics | catalog only |
| ACS tables on SNAP, public assistance, SSI, Medicaid | Census | recipients by place | partly (acs_5_bulk) |
| SNAP participation and state/county data | USDA FNS | recipients, benefits | no |
| TANF caseload and characteristics | HHS ACF | recipients by state, demographics | no |
| SSA OASDI/SSI by county and ZIP | SSA | beneficiaries | no |
| Medicaid/CHIP enrollment | CMS | enrollment by state | no |
| HUD assisted housing (Picture of Subsidized Households), CHAS, Fair Market Rents | HUD | subsidy recipients, cost burden | no |
| SAHIE | Census | uninsured by county | catalog only |

## Crime and criminal background
| Dataset | Owner | Gives | Have? |
|---|---|---|---|
| FBI Crime Data Explorer: NIBRS, UCR summary | FBI | offences by agency/year | declared (fbi.crime_agency), not loaded |
| BJS National Crime Victimization Survey | DOJ BJS | victimization by demographics | no |
| BJS National Prisoner Statistics, NCRP, jail, probation/parole | DOJ BJS | incarceration by state, demographics | no |
| U.S. Sentencing Commission datafiles | USSC | federal sentencing | no |
| FBI NICS background checks | FBI | checks by state/month | no |
Caveat: no joins by person name; crime is agency/area-level only.

## Voting districts, ZIP codes, geography
| Dataset | Owner | Gives | Have? |
|---|---|---|---|
| TIGER/Line, cartographic boundaries, congressional + state legislative districts, voting districts (VTD) | Census | boundaries by vintage | partial (state/county/CBSA/ZCTA) |
| Decennial district summary files (CD/SLD) | Census | demographics by district | catalog only |
| ACS CD profiles | Census | demographics by district | catalog only |
| HUD-USPS ZIP crosswalks (ZIP to tract/county/CD) | HUD | ZIP geography links | no |
| ZCTA relationship files | Census | ZCTA to tract/county | no |
| Redistricting block assignment files | Census/states | block to district | no |
| Election results with district crosswalks | MEDSL / state sources | results by district | declared (elections.results), not loaded |

## Employment, wages, income, business
| Dataset | Owner | Gives | Have? |
|---|---|---|---|
| LAUS | BLS | local unemployment | loaded 9 national series only (verify) |
| QCEW | BLS | jobs and wages by county/industry | declared |
| OEWS (occupational wages) | BLS | wages by occupation/area | no |
| CPI | BLS | inflation | declared |
| LEHD: QWI, LODES, OnTheMap | Census | jobs by workplace/residence, earnings | catalog only |
| CBP, ZIP Business Patterns, Nonemployer | Census | business counts by county/ZIP | have (CBP) |
| BEA Regional: GDP by county/metro/state, personal income, PCE, price parities | BEA | economic output and income | declared |
| IRS SOI: individual income by ZIP and county, state data | IRS | income, taxes paid, by ZIP | no |
| Business Dynamics Statistics | Census | firm births/deaths | catalog only |

## Housing values, tax rates, urban density
| Dataset | Owner | Gives | Have? |
|---|---|---|---|
| ACS B25 tables | Census | values, rents, tenure, cost burden | have (14 groups) |
| FHFA House Price Index | FHFA | prices by metro/ZIP/tract | no |
| HUD FMR, income limits | HUD | rents, thresholds | no |
| Census of Governments / State & local tax collections | Census | tax revenue by government | catalog only (govs*) |
| Property tax rates by state/county | Census / state sources | effective rates (needs source check) | no |
| Urban area delineations, Gazetteer files (land area for density) | Census | density = population / land area | partial |
| USDA ERS Rural-Urban Continuum / Commuting Zones | USDA | urban/rural class | no |

## Education
NCES Common Core of Data, IPEDS, Civil Rights Data Collection; Census SAIPE school districts; ACS education tables.
