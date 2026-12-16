# All-Layers Government Source Contracts (Research Draft — 2026-12-16)

This document records the portable source-acquisition architecture for expanding OpenDiscourse
beyond U.S. Congress (already loaded, normalized, and profiled in `core`/`fact`/`mart`) to
**federal executives, state legislatures, state governors, and local governments**, without
compromising portability (`download -> inventory -> ingest` into `DATA_ROOT`) or identity rules
(official IDs only, never name matching).

## 1. Federal Executives (Presidents & Vice Presidents) — Ready to Build

- **Dataset ID (proposed):** `congress.executives`
- **Publisher:** `unitedstates/congress-legislators` (`executive.yaml`)
- **URL:** `https://raw.githubusercontent.com/unitedstates/congress-legislators/<commit>/executive.yaml`
- **License:** CC0 1.0 Public Domain
- **Size:** ~150 KB (tiny; negligible capacity impact)
- **Identifiers & Join Key:** `bioguide` (when a President/VP previously served in Congress — links directly to existing `core.person` without name matching), plus `icpsr`, `govtrack`, `wikidata`, `thomas`.
- **Target Model:** `core.person`, `core.person_identifier`, `core.membership` (executive organization `ocd-jurisdiction/country:us/government`), plus lossless JSON safety copy in `core.legislator_source_record`.
- **Verification status:** Verified upstream file format; same provider as `load-legislators`.

## 2. State Legislatures (50 States + DC + Territories) — Architecture Confirmed, Audit Ready

- **Dataset ID:** `openstates.dump` -> promoted into `core`/`fact` (Issues `#100`–`#102`)
- **Architecture Decision (ADR-0002, re-verified 2026-12-16):** Keep `opendiscourse` (`core`/`fact`) as the single master database. Keep `openstates` as a read-only monthly snapshot accessed via `openstates_source` FDW. Never insert federal data into the OpenStates Django database.
- **Live Read-Only Baseline (`openstates_source`, measured 2026-12-16):**
  - 56 state/territory jurisdictions, 1,082 legislative sessions
  - 22,702 people, 7,657 legislative seats (`opencivicdata_post`: 5,556 lower, 2,012 upper, 89 unicameral)
  - 1,563,934 bills (1,493,054 state + 70,880 federal), 1,194,492 vote events
  - 13 FDW tables exposed; October 2026 dump already downloaded (not restored).
- **Next Gate:** Finish Story `#100` field-disposition audit (mapping every column of the 13 FDW tables to typed `core`/`fact` columns or lossless source-record JSON) before opening `#101`/`#102` promotion.

## 3. State Governors — Multi-Source Contract Needed (Unverified Endpoints)

No single official U.S. government API covers all 50 governors' terms, vetoes, and executive orders.
A complete, portable governor layer combines three complementary sources:

1. **Bill Signings & Vetoes (already in OpenStates):**
   - State bill actions (`opencivicdata_billaction`) record governor signings, vetoes, pocket vetoes, and legislative overrides. Promoted automatically with Phase 3 state bills.
2. **Governor Terms, Party & Identifiers (needs endpoint verification):**
   - Candidate A: OpenStates API v3 / Plural executive endpoints (check current executive coverage).
   - Candidate B: Peer-reviewed historical governor terms & veto datasets on **Harvard Dataverse / ICPSR** (bulk CSV/JSON, CC-BY/academic license — must verify exact DOI, license, and coverage window before writing a Connector).
3. **State Executive Orders (needs endpoint verification):**
   - Candidate: **QuantGov** state executive order bulk CSV/text archives (must verify license, freshness, and state coverage before writing a Connector).

## 4. Local Governments (Cities & Counties) — Phased Vendor-API Strategy

Local U.S. governance is fragmented across thousands of municipalities; `openstates_source` lists
1,798 municipal jurisdiction shells with **0 sessions, 0 posts, and 0 bills**.

1. **Primary Portable Source — Granicus Legistar Public Web API:**
   - **Pattern:** `https://webapi.legistar.com/v1/{Client}/` (public OData REST API; e.g. `nyc`, `chicago`, `seattle`, `kingcounty`, `oakland`, `boston`, etc.)
   - **Verified live check (2026-12-16):** Unauthenticated `GET https://webapi.legistar.com/v1/seattle/bodies?$top=3` returned **HTTP 403** (401 bytes). Legistar requires a registered API token or city-specific Socrata/open-data portal; do not assume unauthenticated bulk access.
   - **Core Endpoints:** `/matters` (ordinances/resolutions), `/matters/{id}/histories` (actions), `/events` (council/committee meetings), `/eventitems/{id}/votes` (individual council member roll-call votes), `/persons` and `/officerecords` (council members & terms).
   - **Target Model:** Maps directly into `core.jurisdiction`, `core.division` (`ocd-division/country:us/state:.../place:...`), `core.organization`, `core.person`, `core.bill`, `core.roll_call`, `fact.member_vote`, with raw JSON retained in `DATA_ROOT` and `*_source_record`.
   - **Next Gate:** Obtain a Granicus Legistar API token (or select a public Socrata/Council Data Project city portal) before running a bounded single-city pilot.
2. **Secondary Open-Source Ecosystem — Council Data Project (CDP):**
   - Open-source Python framework (`cdp-scrapers` / `cdp-backend`) for cities/counties with meeting transcripts, legislation, and votes; evaluate for reuse (`reuse.md`) alongside Legistar.
