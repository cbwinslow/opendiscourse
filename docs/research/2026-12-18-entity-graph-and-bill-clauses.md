# Entity Graph, Bill Clauses, and Portable Research Portal Blueprint

**Date:** 2026-12-18
**Status:** Architecture proposal for Phase 7D (no schema migration required)
**Scope:** how to answer "everything about this person or organization" across
laws, bills, votes, memberships, money, lobbying, grants, and court cases; how
GovInfo BILLS XML becomes searchable clauses; and how the whole pipeline stays
portable for any citizen checkout.

## 1. Principles

1. **Official identifiers join records; display names never do.** Every link
   between two domains goes through an identifier in `core.person_identifier`
   or `core.organization_identifier` (for example `bioguide`, `ocd`, `fec`,
   `ein`, `uei`, `senate_lda_registrant`, `senate_lda_client`, or future
   `courtlistener` IDs). Name similarity may suggest a review task, never a
   stored join.
2. **Every fact keeps a primary-source path.** Rows carry a canonical URL,
   `ingest.artifact` ID, source member/key, SHA-256 checksum, and load run.
3. **No opaque scores and no verdict labels.** Marts expose timelines, amounts,
   counts, and both sides of a record. Reliability is a tier
   (`established`, `estimated`, `exploratory`) plus a `metric_version`.
4. **Raw evidence is retained.** Parsers can be improved and re-run from
   `DATA_ROOT`; retained files are never overwritten or deleted.
5. **No machine-specific paths or credentials in code.** Sources come from
   public HTTPS endpoints into the operator's `DATA_ROOT`.

## 2. What exists today (verified 2026-12-18 on port 5434)

### Identity anchors

- `core.person` (33,094 rows) and `core.person_identifier`
  (primary key `namespace, external_id`). Live namespaces include
  `bioguide` (12,785), `govtrack` (12,798), `wikipedia`, `wikidata`, `icpsr`,
  `house_history`, `fec` (1,740), `opensecrets` (1,443), `ocd`, `votesmart`,
  `ballotpedia`, social handles, and others.
- `core.organization` (3,970 rows) and `core.organization_identifier`
  (primary key `namespace, external_id`). Live namespaces:
  `ocd` (3,181), `ein` (500), `uei` (127), `senate_lda_client` (100), and
  `senate_lda_registrant` (62). Organization types include `committee`,
  `subcommittee`, `nonprofit`, `award_recipient`, `lobbying_client`,
  `lobbying_registrant`, `executive`, `legislature`, and chambers.

### Evidence domains already loaded

| Domain | Tables / marts | Join key |
|---|---|---|
| Bills, actions, amendments, summaries, subjects, laws | `core.bill`, `core.bill_action`, `core.bill_amendment`, `core.bill_summary`, `core.bill_subject`, `core.bill_law`, `mart.mart_bill_overview` | `core.bill_identifier` |
| Bill text versions | `core.document` (`document_type` = BILLS XML version), `core.bill_document`, `core.bill_text_source_record` | bill + version, artifact/member |
| Votes | `core.roll_call`, `fact.member_vote`, `mart.mart_member_vote_history`, `mart.mart_state_member_voting_profile` | `person_id`, `roll_call_id` |
| Memberships, committees, leadership | `core.membership`, `core.committee_assignment`, `core.person_leadership`, `core.post`, `mart.mart_member_current_committees` | `person_id`, `organization_id` |
| Campaign finance and disclosures | `mart.mart_member_campaign_finance`, `mart.mart_house_disclosure_filings` | `person_id` via FEC/BioGuide |
| Lobbying | `core.document` (`senate_lda_filing`), `mart.mart_lobbying_filings` | `organization_id` by LDA IDs |
| Nonprofits | `core.document` (`irs_form_990`), `mart.mart_nonprofit_organizations` | `organization_id` by EIN |
| Federal awards | `core.document` (`usaspending_award`), `mart.mart_federal_awards_by_district` | `organization_id` by UEI |
| Text chunks | `core.document_chunk` (currently empty), `core.embedding` | `document_id` |

### Gaps this blueprint closes

- No unified entity-profile view or category marts that return every linked
  domain with source links in one shape.
- No clause chunker for BILLS XML (full text lives in
  `core.bill_text_source_record.record` and retained XML artifacts; typed
  `core.document` rows currently carry metadata, not text).
- Court dockets/opinions, Congressional Record speeches, and committee hearings
  are not yet registered or ingested (now added to `inventory/dataset-roadmap.yaml`).

## 3. (a) Unified entity-linked research views

### Canonical resolution path

People:

```sql
SELECT person_id
FROM core.person_identifier
WHERE (namespace, external_id) IN (
  ('bioguide', :bioguide_id),
  ('fec', :fec_candidate_id)
);
```

Organizations:

```sql
SELECT organization_id
FROM core.organization_identifier
WHERE (namespace, external_id) IN (
  ('ein', :ein),
  ('uei', :uei),
  ('senate_lda_registrant', :registrant_id),
  ('courtlistener', :courtlistener_party_id)
);
```

If a requested identifier is absent, return an explicit `unresolved` result.
Never fall back to `full_name = :name` or a fuzzy match.

### Proposed read-only marts (views over existing core/fact)

No new tables are required; each mart unions rows into a common shape with a
`domain`, `entity_role`, timestamp, amount when present, descriptive fields,
and primary-source links.

1. `mart.mart_person_evidence` (grain: one evidence row per person/domain item)
   - Bills sponsored/cosponsored: `core.bill_sponsorship` joined to
     `core.bill` and `mart.mart_bill_overview`.
   - Votes: `fact.member_vote` + `core.roll_call`, including vote value and
     roll-call source URL.
   - Amendments and committee roles: `core.bill_amendment`,
     `core.committee_assignment`, `core.membership`, `core.person_leadership`.
   - Money: campaign finance and STOCK Act disclosure rows keyed by
     `person_id` (from existing BioGuide/FEC links).
   - Future domains: witness appearances (`govinfo.hearings`) and floor
     speeches (`govinfo.congressional_record`) keyed by BioGuide; judicial
     roles (`courtlistener.cases`) keyed by a reviewed person namespace.
   - Required columns: `person_id`, `domain`, `source_record_id`,
     `occurred_at`, `title`, `role`, `amount`, `canonical_url`,
     `source_artifact_id`, `reliability_tier`, `metric_version`.

2. `mart.mart_organization_evidence` (grain: one evidence row per
   organization/domain item)
   - Lobbying filings where the organization is registrant or client
     (`mart.mart_lobbying_filings`).
   - IRS Form 990 filings and nonprofit profile
     (`mart.mart_nonprofit_organizations`).
   - Federal awards and grants where the organization is recipient by UEI
     (`mart.mart_federal_awards_by_district`), including district and agency.
   - Committee/legislature roles and bill sponsorships linked through
     `core.membership`, `core.bill_sponsorship`.
   - Future: court party/amicus rows from `courtlistener.cases` and hearing
     witnesses from `govinfo.hearings`, resolved only by official EIN/UEI or
     CourtListener IDs.
   - Same required columns as the person mart.

3. Entity profile endpoints (read-only) built over those marts:
   - `GET /entities/person/{identifier_namespace}/{external_id}`
   - `GET /entities/organization/{identifier_namespace}/{external_id}`
   Each response contains `entity`, `identifiers[]` with their namespaces,
   `evidence[]` ordered by date with `canonical_url` and `source_artifact_id`,
   and `coverage_notes[]` naming domains not yet loaded (`court cases`,
   `floor speeches`, `hearing witnesses`).

### Example person query

```sql
WITH target AS (
  SELECT person_id FROM core.person_identifier
  WHERE namespace = 'bioguide' AND external_id = :bioguide_id
)
SELECT domain, source_record_id, occurred_at, title, role, amount,
       canonical_url, source_artifact_id, reliability_tier, metric_version
FROM mart.mart_person_evidence
WHERE person_id = (SELECT person_id FROM target)
ORDER BY occurred_at DESC NULLS LAST;
```

Primary-source links are mandatory in every domain: bill pages on
Congress.gov/GovInfo, roll-call pages, FEC/disclosure document URLs, LDA
filing URLs, USAspending award URLs, IRS filing/index URLs, CourtListener
docket URLs, and GovInfo package/PDF URLs. When a source supplies no URL, the
row keeps its `source_artifact_id` and checkable `source_key` instead of
inventing one.

### Identity safeguards

- `core.person` name fields are guarded by `core.guard_person_names()`; new
  identifiers are added only with their source artifact/run.
- Person-keyed joins for FEC, disclosures, lobbying officials, and future court
  witnesses remain gated by `identitygate.require_person_join`. Organization
  joins use official identifiers (EIN/UEI/LDA/CourtListener ID) directly.
- Any uncertain identity is stored as a review candidate outside `core`
  evidence, not silently merged.

## 4. (b) GovInfo BILLS XML to clause chunks

### Input already retained

`ingestion/bill_text.py` downloads GovInfo BILLS bulk zips into `DATA_ROOT`,
registers the artifact, and inserts each bill version as a typed
`core.document` row (when the bill exists) plus a lossless
`core.bill_text_source_record` row containing the parsed XML record. Retained
zip members are the immutable authoritative bytes.

### Proposed chunking stage

Add a deterministic pipeline step (`research-db chunk-bills`, or a stage after
bill-text publish) that reads retained BILLS XML/record for each
`core.bill_text_source_record` and writes `core.document_chunk` rows for its
`document_id`:

1. **Locate structure.** Parse the BILLS XML hierarchy
   (`legis-body` → `division` → `title` → `subtitle` → `part` →
   `subpart` → `section` → `subsection` → `paragraph` → `clause`). Keep the
   structural path as an array such as
   `["section:1201", "subsection:a", "clause:2"]`.
2. **Clause-first chunking.** One chunk per lowest meaningful structural unit
   (typically a section or clause). A clause is split only if it exceeds the
   token budget (default 1,200 tokens, 150-token overlap) at sentence
   boundaries; never split mid-number or mid-citation. Merge tiny adjacent
   units only within the same section up to a 150-token floor.
3. **Stable ordinals and checksums.** `ordinal` increases from 0 in document
   order; `checksum_sha256` is the SHA-256 of normalized chunk text.
   Re-running is idempotent on `(document_id, ordinal)` and
   `(document_id, checksum_sha256)`; changed XML requires a new bill-text
   version or explicit rebuild of that document's chunks.
4. **Metadata for provenance and search.** `core.document_chunk.metadata`
   stores `bill_stage`, `version_code`, `congress`, `bill_type`,
   `bill_number`, `section_number`, `heading`, `path`, `char_start`,
   `char_end`, `xml_xpath`, and `source_record_id`. `token_count` is recorded
   for index sizing.
5. **Read-only search first.** Add full-text indexes in a later migration
   (for example a generated `tsvector` or expression GIN index over
   `text`) and expose search through a read-only query/mart. Because
   `core.document_chunk` already exists and has unique constraints on
   `(document_id, ordinal)` and `(document_id, checksum_sha256)`, no schema
   change is required to start chunking.

### Entity tagging: deterministic first, exploratory second

- **Deterministic tags** (`reliability_tier='established'`) come from
  structured metadata, not text guessing:
  - bill identifiers/sponsors from `core.bill` and `core.bill_sponsorship`;
  - explicit citation patterns for U.S. Code sections, public laws, and
    agency names mapped through a versioned lookup table;
  - identifiers explicitly printed in the XML (`<ref>` attributes with
    `href` to bill/public-law IDs).
- **Exploratory tags** (`reliability_tier='exploratory'`) come from
  dictionary/regex or model extraction over clause text. They are stored with
  the model/rule name, version, confidence, and exact `char_start`/`char_end`
  offsets, and are never promoted into `core` relationships without review.
- **No name matching into `core.person` or `core.organization`.** Tags point
  to `core.bill`, `core.document_chunk`, or a proposed `fact.text_entity_tag`
  evidence table keyed by `(chunk_id, tag_type, tag_value, rule_version)`, with
  a source URL/xpath. Person/organization resolution requires an official
  identifier or the existing `identitygate` review flow.

### Query example: find clauses about a topic and link to a member

```sql
SELECT d.congress, d.bill_type, d.bill_number, d.canonical_url,
       c.ordinal, c.metadata->>'section_number' AS section,
       left(c.text, 240) AS excerpt
FROM core.document_chunk c
JOIN core.document d USING (document_id)
WHERE d.document_type = 'govinfo_bill_text'
  AND c.text ILIKE '%rural broadband%'
ORDER BY d.congress DESC, d.bill_type, d.bill_number, c.ordinal;
```

## 5. (c) Portable decoupled pipeline

Every source follows the same ten-stage Connector contract:

```
download (official HTTPS, zero-auth where possible)
  -> retained raw file in DATA_ROOT with SHA-256
  -> ingest.artifact registration + capacity gate
  -> stage/normalize/validate
  -> ingest into core/fact by official identifiers
  -> dbt staging/marts (versioned metrics, reliability tiers)
  -> read-only query/API/export
```

Guarantees for any citizen checkout:

- **Portable configuration:** `DATA_ROOT` comes from settings/environment;
  no loader or default reads a homelab, `/mnt`, or legacy lake path. `.env`
  and secrets are never committed. Public sources need no API key; optional
  keyed sources declare it in `inventory/sources.yaml`.
- **Bounded pilots:** each Connector enforces request limits and time windows
  (`--limit`, `--fiscal-year`, `--year`) and a capacity preview with a safety
  reserve. Multi-GB bulk downloads require explicit operator approval.
- **Raw evidence discipline:** downloads are written through
  `artifact_storage.retained_path` with content checksum; existing retained
  files are never overwritten or deleted. Artifact lookups use the newest
  usable version, never an unverified provisional row.
- **Adoption-safe schema:** reusable ingestion runs on the existing
  `core`/`fact` schema where possible; any new migration must be additive,
  pass `scripts/render_baseline_ddl.py --check`, and preserve current rows.
- **Derived outputs are rebuildable:** dbt models can be rebuilt from
  `DATA_ROOT` + Postgres; marts carry `metric_version` and `reliability_tier`.
  No market-price or news product, no opaque scores or verdict labels.
- **Read-only access:** researcher exports are allowlisted relations (see
  `src/opendiscourse_research/exports.py`); a future API should expose the
  same allowlisted marts/endpoints without arbitrary SQL and with rate limits.
- **Portable verification:** `just check-fast`, affected DB tests without
  `-n auto`, dbt tests on changed marts, `scripts/render_baseline_ddl.py
  --check`, and inventory contract tests are the acceptance gate for every
  change.

## 6. Delivery sequence

1. **Now (Phase 7D):** roadmap entries registered above; this blueprint.
2. **Next implementation slice:** entity evidence marts
   (`mart_person_evidence`, `mart_organization_evidence`) over live domains;
   no new download required.
3. **Next data slice:** BILLS XML clause chunker into `core.document_chunk`
   with deterministic tagging and a full-text read-only search path.
4. **Follow-on connectors (each with its own written contract and bounded
   pilot):** `courtlistener.cases`, `govinfo.congressional_record`, and
   `govinfo.hearings`, following the same Connector pattern, then adding their
   evidence unions to the two entity marts.
