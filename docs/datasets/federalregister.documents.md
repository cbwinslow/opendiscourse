# Federal Register documents (1994 on)

The daily record of what federal agencies and the President publish: rules, proposed rules, notices, executive orders and proclamations.

- **Load or refresh:** `research-db sync-federal-register --year 2026` (no key). It asks the publisher how many documents each day has, reads the days that differ and the last 45 days, and goes on where it stopped.
  `--again` reads a whole year once more, for corrections made later than that.
- **Tables:** `core.federal_register_document` (one row for each document), `core.federal_register_document_agency`, `core.federal_register_document_cfr` (the regulations it changes), `core.federal_register_agency`.
- **Key:** publication date and document number. The number alone is not unique: a few were used on two dates.
- **Join:** agencies on `agency_id`; regulations on title and part; a rulemaking across its proposed and final rule on `regulation_ids` or `docket_ids`.
- **Ready-made summary:** `mart.mart_agency_rulemaking_year`, rules, proposed rules, notices and pages for each agency and year. Never add agencies together: a document counts for every agency it names. Use `scope = 'all'` for the total. In 1994 nearly no document has a type.
- **Laws:** `mart.mart_rule_legal_basis` leads from a rule to the sections of the U.S. Code, public laws and executive orders on which the regulations it changes say they rest: 117,480 rules and 74,134 proposed rules.
  It names what the whole part rests on, not the law behind one change, and `basis` says which edition was read. Authority lines cite the Code far more often than the law itself, so to go from a law to its rules, join `mart.mart_code_section_law` on `usc_identifier`.
  It holds laws of every period. Those before 1957 are found by the date and chapter in the credit: 13,739 credits lead to a law of 1874-1950 and 4,368 to one of 1951-1956; 39 lead to none. With `role = 'wrote'` it leaves out acts to which a later law added the section.
  Of 1,464 rules that name a law in their own title or abstract, the authority line names the same law for 163 and a section made or amended by it for 830 (57%); for a law taken from another rule it is 3%. The rest is a gap: the views do not prove that a rule has nothing to do with a law.
- **Not here:** the full text (its addresses are), issues before 1994, public comments. Presidents are not matched to persons.
- **Checks:** `federal-register-complete`, `federal-register-agencies-listed`.

```sql
-- Final rules of one agency that changed Title 40, newest first
SELECT d.publication_date, d.title, c.cfr_part FROM core.federal_register_document d
JOIN core.federal_register_document_cfr c USING (publication_date, document_number)
JOIN core.federal_register_document_agency a USING (publication_date, document_number) JOIN core.federal_register_agency g USING (agency_id)
WHERE d.document_type = 'Rule' AND c.cfr_title = 40 AND g.slug = 'environmental-protection-agency' ORDER BY 1 DESC LIMIT 20;
```

```sql
-- Final rules since 2010 that rest on sections the Affordable Care Act (Public Law 111-148) made or amended
SELECT DISTINCT b.publication_date, b.document_number, b.cfr_title, b.cfr_part FROM mart.mart_rule_legal_basis b
JOIN mart.mart_code_section_law s USING (usc_identifier)
WHERE s.public_law = '111-148' AND s.role = 'wrote' AND b.document_type = 'Rule' AND b.form <> 'range' AND b.publication_date >= '2010-03-23' ORDER BY 1;
```
