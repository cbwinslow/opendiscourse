# Federal Register documents (1994 on)

The daily record of what federal agencies and the President publish: rules, proposed rules, notices, executive orders and proclamations.

- **Load or refresh:** `research-db sync-federal-register --year 2026` (no key). It asks the publisher how many documents each day has, reads the days that differ and the last 45 days, and goes on where it stopped.
  `--again` reads a whole year once more, for corrections made later than that.
- **Tables:** `core.federal_register_document` (one row for each document), `core.federal_register_document_agency`, `core.federal_register_document_cfr` (the regulations it changes), `core.federal_register_agency`.
- **Key:** publication date and document number. The number alone is not unique: a few were used on two dates.
- **Join:** agencies on `agency_id`; regulations on title and part; a rulemaking across its proposed and final rule on `regulation_ids` or `docket_ids`.
- **Ready-made summary:** `mart.mart_agency_rulemaking_year`, rules, proposed rules, notices and pages for each agency and year. Never add agencies together: a document counts for every agency it names. Use `scope = 'all'` for the total. In 1994 nearly no document has a type.
- **Laws:** only about 1% of rules and proposed rules name a public law in their title, abstract, action or dates, so those fields cannot link rules to laws.
- **Not here:** the full text (its addresses are), issues before 1994, public comments. Presidents are not matched to persons.
- **Checks:** `federal-register-complete`, `federal-register-agencies-listed`.

```sql
-- Final rules of one agency that changed Title 40, newest first
SELECT d.publication_date, d.title, c.cfr_part FROM core.federal_register_document d
JOIN core.federal_register_document_cfr c USING (publication_date, document_number)
JOIN core.federal_register_document_agency a USING (publication_date, document_number) JOIN core.federal_register_agency g USING (agency_id)
WHERE d.document_type = 'Rule' AND c.cfr_title = 40 AND g.slug = 'environmental-protection-agency' ORDER BY 1 DESC LIMIT 20;
```
