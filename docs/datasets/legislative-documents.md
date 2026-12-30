# Texts: bills, laws, reports, hearings, floor debates, court cases

Published documents of Congress and lists of court cases. One row in `core.document` is one document; its text is in `core.document_chunk`, cut into numbered pieces.

| `document_type` | What | Years | Load with |
|---|---|---|---|
| `govinfo_bill_text` | text of a version of a bill | 2013 on | `sync-bill-text` |
| `govinfo_bill_html` | the same as plain text, where GovInfo has no XML | 1993-2012, and about 150 later ones | `backfill-govinfo-collection --collection BILLS` |
| `govinfo_plaw`, `govinfo_crpt`, `govinfo_cdoc` | public laws, committee reports, House and Senate documents | 1995 on; documents 1862 on | `backfill-govinfo-collection` |
| `govinfo_hearing` | a committee hearing | 1957 on; its text since about 1993 | `load-govinfo-hearings` |
| `govinfo_crec_granule` | one item of the Congressional Record | 1994 on | `backfill-govinfo-record` |
| `federal_court_case` | a case with a published opinion; a list, without the opinion | 2000 on | `load-court-cases` |
| `bill_text_version` | a link to a version of a bill listed by Congress.gov, without text | | `sync-congress-bills` |

Other sources share this table: lobbying filings, nonprofit returns, House disclosures and state documents have their own guides. **Always filter `document_type`.**

- **Identity:** `source_key` is the publisher's package name, such as `BILLS-118hr82enr`. `canonical_url` opens the original.
- **To a bill:** `congress`, `bill_type` and `bill_number` on the document; more bills named in a report or hearing are in `metadata`.
- **To a member:** BioGuide numbers in `metadata`, only where the publisher gives them. `mart.mart_floor_speeches` and `mart.mart_hearing_roster` use them.
- **Finished views:** `mart.mart_bill_clauses` (sections of a bill), `mart.mart_record_bill_references`, `mart.mart_federal_court_cases`.

## Traps
- **A bill has several versions** (introduced, reported, passed, enrolled). `version_code` says which; `enr` is the one that passed both chambers.
- **Hearings of 1957-1987 are scans.** We hold title, date, committee, members and the link to the PDF, not the words; `metadata.text_available` is false. GovInfo lists nearly none for 1982-1990 and 1992.
- **Hearings are published late**, some years after they took place, and some never.
- **`published_at` of a court case is the date of its latest opinion**, not the filing date.
- **Some GovInfo records are incomplete.** `BILLS-108hr10v1rh` lacks its number; the loader then reads the package name.

## Example
```sql
SELECT d.source_key, d.published_at::date, d.title FROM core.document d
WHERE d.document_type = 'govinfo_plaw' AND d.congress = 118 ORDER BY d.published_at DESC LIMIT 5;
```

Field lists: [GovInfo collections](../../inventory/fields/govinfo.collection.yaml), [hearings](../../inventory/fields/govinfo.hearings.yaml),
[Congressional Record](../../inventory/fields/govinfo.congressional_record.yaml), [court cases](../../inventory/fields/govinfo.uscourts.yaml).
