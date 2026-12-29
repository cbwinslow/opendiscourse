# Federal Register documents (1994 on)

The daily record of what federal agencies and the President publish: rules, proposed rules, notices, executive orders and proclamations.

- **Load or refresh:** `research-db sync-federal-register --year 2026` (no key). It asks the publisher how many documents each day has, reads the days that differ and the last 45 days, and goes on where it stopped.
  `--again` reads a whole year once more, for corrections made later than that.
- **Tables:** `core.federal_register_document` (one row for each document), `core.federal_register_document_agency`, `core.federal_register_document_cfr` (the regulations it changes), `core.federal_register_agency`.
- **Key:** publication date and document number. The number alone is not unique: a few were used on two dates.
- **Join:** agencies on `agency_id`; regulations on title and part; a rulemaking across its proposed and final rule on `regulation_ids` or `docket_ids`.
- **Not here:** the full text (its addresses are), issues before 1994, public comments. Presidents are not matched to persons.
- **Checks:** `federal-register-complete`, `federal-register-agencies-listed`.

```sql
-- Final rules of one agency that changed Title 40, newest first
SELECT d.publication_date, d.title, c.cfr_part FROM core.federal_register_document d
JOIN core.federal_register_document_cfr c USING (publication_date, document_number)
JOIN core.federal_register_document_agency a USING (publication_date, document_number) JOIN core.federal_register_agency g USING (agency_id)
WHERE d.document_type = 'Rule' AND c.cfr_title = 40 AND g.slug = 'environmental-protection-agency' ORDER BY 1 DESC LIMIT 20;
```
