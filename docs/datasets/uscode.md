# U.S. Code: what federal law says, now and in every year since 1994

The general and permanent laws in force, arranged by subject in titles and sections. `core.law_document` has the laws as Congress passed them; here is what they add up to.

- **Load or refresh:** `research-db sync-us-code` (no key). Only new or changed files are downloaded. `--current` for the Code as it stands, `--year 2015` for one yearly edition.
- **Tables:** `core.usc_unit` (a section, or a heading above sections, in one edition), `core.usc_note` (amendments, effective dates and other notes below a section), `core.usc_text` (each distinct text once), `core.usc_text_reference` (what a text cites), `core.usc_edition`, `core.usc_file`.
- **Views:** `core.us_code_section` is the current Code; `core.us_code_section_history` shows from which to which yearly edition a section had the same words.
- **Join:** `identifier`, such as `/us/usc/t42/s1983`, is the address that laws use in `core.law_reference.target`. A law often names a subsection: cut its address after the section. A few addresses stand twice in one edition (6 to 16 in those tested): the law has two sections with that number, such as `/us/usc/t28/s1932`, or the front pages and the table of a title in pieces both carry the title. Count sections by `file` and `entry`, not by address.
- **Releases and years:** `edition` is a year, or the last law included, such as `119-154`. Releases mark what they cite; yearly editions do not. The two are typeset differently, so compare a year with a year and a release with a release.
- **Appendices** (court rules, reorganization plans, the old title 50 appendix) are titles such as `28A`. One appendix can hold several acts that each have a section 1; those have no `identifier`.
- **Status:** releases say whether a section was repealed, omitted, transferred, renumbered or reserved. Yearly editions mark only repealed and omitted ones; for the others read the heading ("§31. Transferred").
- **Titles in pieces:** titles 12, 13, 14 and 51 of 2010 have no whole page, and the page of the title 28 appendix of 1998 and 1999 is broken. Their chapters or sets of rules are loaded one by one, so `file` ends in a piece such as `-chap7`. In 1998 and 1999 GovInfo gives two slightly different copies of the Rules of Civil Procedure and of the Court of Federal Claims (`-app-dup3`/`-dup4`, `-dup7`/`-dup8`); both are here.
- **Not here:** pictures; titles GovInfo leaves out of some years, such as 7, 28 and 39 of 1994 (listed in `inventory/corrections/known_errors.yaml`; check `us-code-titles-absent` fails on any other); and 47 PDFs of 1994-2005 that its record lists without a name (`core.usc_edition.only_pdf`, ending in `-unnamed`). Four of the five that were opened are the appendix of the title, one a second copy of the title. The newest year is incomplete until all titles are printed.
- **Not every title is itself the law.** Where a title was not enacted as such, the Statutes at Large (`core.law_document`) are the legal evidence.
- **Cited sections that have no row of their own.** Release `119-162not155` cites 64,606 different sections; 8,550 (13%) have no `identifier` of their own in it. Measured 2026-12-30:
  - 2,739 stand in an entry for several sections, all of them no longer in force, such as `/us/usc/t42/s7831...7835` (repealed). Read both ends of such an `identifier`; some name two addresses with a blank between them.
  - 2,737 are in a yearly edition we hold and have since left the Code or moved, such as `/us/usc/t41/s251`. Look in `core.us_code_section_history`.
  - 2,489 are in no edition since 1994. Most looked at are old numbers in notes, such as 31 U.S.C. 529 from before title 31 was renumbered in 1982; they were not traced one by one.
  - 585 are written with a long dash. Many are ranges such as `/us/usc/t16/s1–4`; the others are single sections with a dash in their number.
- **Links the publisher cut short.** In that release some 600 of the 324,221 links to sections end too early: `5 U.S.C. 5701–5707` leads to `s5701–570`, and `42 U.S.C. 1395l`, with its l in italics, leads to `s1395`.
  About 280 of the links before an italic letter lead to another section that exists. The printed words in `core.usc_text.body` are whole; `target` and `printed` are kept as published. So do not count citations of sections such as 42 U.S.C. 1395 or 15 U.S.C. 78 by `target` alone.
- **Checks:** `us-code-complete`, `us-code-titles-absent`.

```sql
-- How one section changed over the years
SELECT h.first_edition, h.last_edition, left(t.body, 200) FROM core.us_code_section_history h LEFT JOIN core.usc_text t USING (text_id)
WHERE h.identifier = '/us/usc/t42/s1395' ORDER BY 1;
```
