# Laws as passed (1789 to today)

Every volume of the Statutes at Large, and the single laws of recent Congresses that are not bound yet.

- **Load or refresh:** `research-db sync-laws` (no key). Only new or changed files are downloaded. `--volume 97` or `--congress 119` for one.
- **Tables:** `core.law_document` (a law, resolution, proclamation or treaty), `core.law_piece` (its sections and the text around them, in order), `core.law_reference` (what it cites), `core.law_file`.
- **View:** `core.public_law` has each numbered law once; a recent law stands in both collections and the bound volume wins.
- **Join:** `law_type` and `law_number` to `core.bill_law`. Laws before 1957 have a chapter number (`printed_number`) and a citation such as `49 Stat. 1984`.
- **Also in the database:** the plain text of each public law since 1995 for text search (`govinfo.collection`, `core.document`). Use the tables here for sections, references and older laws.
- **Not here:** what the law says today (that is the U.S. Code), and the scanned pictures, which are kept but not read. Old volumes have reading errors, and few references are marked before about 1950.
- **Wrong numbers:** GovInfo gives 38 laws a wrong number, such as 103-800 for 103-300. `law_number` holds the true one, `printed_number` the publisher's; the list with evidence is `inventory/law_numbers.yaml`.
- **Missing at the publisher:** the file of volume 69 lacks Public Law 84-120, and that of volume 70 lacks 84-468 to 84-484 (it holds pages 84 to 86 twice instead).
- **Checks:** `laws-complete`, `laws-numbered-without-gap`, `laws-one-law-per-number`, `laws-of-bills-have-text`.

```sql
-- Laws that name section 1395 of title 42 of the U.S. Code
SELECT DISTINCT d.document_date, d.law_number, d.title FROM core.law_reference r JOIN core.law_document d USING (file, document)
WHERE r.target = '/us/usc/t42/s1395' OR r.target LIKE '/us/usc/t42/s1395/%' ORDER BY 1;
```
