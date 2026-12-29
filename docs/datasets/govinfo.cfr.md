# Code of Federal Regulations, yearly editions (1996 on)

All rules of federal agencies in force, as printed once a year.

- **Load or refresh:** `research-db sync-cfr --year 2025` (no key). The zip of a year is downloaded once and again only when the publisher changed it.
- **Tables:** `core.cfr_unit` (a section, appendix or heading in one edition), `core.cfr_text` (each distinct text once), `core.cfr_volume` (the printed volumes and what was left out of each).
- **History:** `core.cfr_section_history` shows from which to which edition a section had the same words. A section whose `text_id` differs between two editions was changed.
- **Join:** title and part to `core.federal_register_document_cfr`. `cfr_part` is the printed part. The number of a section can appear more than once in an edition, for example when two versions are printed. It is empty for a few pieces per edition (at most 21) that the publisher marked as a section without a number: notes on authority, tables and links to amendments.
- **The law behind a regulation:** `mart.mart_regulation_authority` has the authority line of each part in every edition, and `mart.mart_authority_citation` the sections of the U.S. Code, public laws and
  executive orders it cites. 98% of the single sections cited stand in some edition of the Code since 1994; the rest are misprints, or were gone before 1994, and are marked `not_found`. In 85 lines read by hand no citation was wrong and one was missed (since corrected).
- **Not here:** pictures (their names are in the text), contents pages and indexes, changes within a year, and the daily eCFR. The newest edition is incomplete until all volumes are printed; 1996 has only 51 volumes.
- **Checks:** `cfr-editions-complete`, `cfr-text-accounted`.

```sql
-- How one section changed over the years
SELECT h.first_edition, h.last_edition, left(t.body, 200) FROM core.cfr_section_history h JOIN core.cfr_text t USING (text_id)
WHERE h.cfr_title = 40 AND h.number = '50.4' ORDER BY 1;
```
