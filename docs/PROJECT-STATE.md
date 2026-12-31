# Project state and handoff

**New notes go in [`docs/log/`](log/), one file each, since 2026-12-31.** This file keeps the older ones; search it, and add nothing here.

**Detailed race, ethnicity and tribe groups of 2020: loader written, not loaded yet (2026-12-30, `CLO-327`).** `load-statistics population_groups --year 2020` reads Census's Detailed DHC-A (people by sex and age) and DHC-B (kind of household, owned or rented):
21,822,888 counts for 2,996 group codes in 119,412 areas down to the tract, into `fact.population_group_count` with `fact.population_group` and `fact.population_group_line` (migration `a6d3f8b1c472`; design in the addendum of ADR 0012).
- Tested on the complete published files (23 minutes, 1.7 GB): every stored value equals the files, every area is one of the 2020 census, every group has a name, and the parts of each table add up to its total wherever no count is withheld.
- A withheld count (1,041,701) is NULL, and an area without a row was not published. Counts carry noise, so areas and groups must never be added up; the guide says so.
- `population-groups-complete` and `population-groups-add-up` check it. The charter no longer lists the redistricting file as missing.

**First study of a law with our own data: the Medicaid expansion (2026-12-31; no schema change).** [The note](research/2026-12-31-medicaid-expansion-and-the-uninsured.md) fixes its method before the result, in a commit of its own.
From 2013 to 2015-2019 the uninsured share of poor adults fell 5.2 points more in the 26 states that expanded in 2014 than in the ten that never did (range 2.4 to 7.8); published studies find a similar size. For 2024 the difference is near zero, with a range too wide to say it is gone.
- Missing for it: when each state expanded, and what the new group costs. Two files of the Centers for Medicare & Medicaid Services hold both; the script reads them directly.
- Trap: a hand-written join against `fact.acs_area_value` (2,856 parts) can use up the locks of the whole database. Use `fact.acs_area_numbers`.

**`fact.acs_bulk_estimate` (105 GB) proven and deleted (2026-12-30, approved 2026-12-23 and again 2026-12-30).** Dropped on the live database by #440; free space went from 730 to 835 GB. The first table of ACS figures: 2021-2024, five-year, states and counties, one row per number. The three conditions, checked before the drop:
- Replacement loaded and every value found: all 315,530,186 rows of 1,840 source files compared with `fact.acs_area_value`. 314,429,940 are equal; 1,100,246 are empty in the old table where the new one keeps the publisher's code (such as -666666666). None missing, none different (`meta/acs-old-proof.log`: `PROVEN`, one line per file in `acs-old-proof.jsonl`). Rows were matched by their line in the published file and by area code; in 116 table releases with shifted lines, by the n-th row of the same area code.
- A test restore works: `meta/restore-drill.log`, 2026-12-26 `DRILL PASSED`. The backup leaves out the rows of the replacement, so its original files were checked as well: all 21 match their registered checksums (`meta/acs-files-proof.log`).
- Fault found in the old table: 41.2 million rows for parts of a state (urban, rural, in a metropolitan area) stood under the plain code of the state, so one state had many values for one field. The new tables keep them apart by `component`.
- Migration `f3b8d6a1e924` refuses while the area tables lack a table of a release. The commands `acs-bulk-stage` and `acs-bulk-load` are gone (`load-area-tables` replaces them); `stage.acs_bulk_row` (5.6 GB) stays until the operator agrees.

**Search 81,294 federal dataset records on this machine (2026-12-31; no schema change).** `scripts/search_catalogs.py` saves the dataset lists of 28 federal catalogs and searches titles, descriptions and keywords, without a key.
It complements `scripts/discover_datagov.py`, which asks Data.gov ten records at a time. The same dataset can appear in two lists. Not covered: Treasury and HUD's main site (no list found); Homeland Security and Commerce (refused).

**Summary File 1 of the 2010 census is loaded in full (2026-12-30).** All its 333 tables, 3,467,395,255 area rows. States, counties, tracts, block groups and blocks each add up to 308,745,538 people without Puerto Rico (`census-adds-up`), and every table has exactly the areas counted when it was proved (`census-values-match-list`). `census-tables-complete` now fails only for 2000, of which 5 of 286 tables are held: the operator still has to accept four median ages that the publisher's own files state differently. Other files of each census (2010: Summary File 2, the American Indian and Alaska Native file, the island areas and more) are not loaded; the list is in `docs/research/2026-12-25-census-completeness.md`.

**Six new sources researched at the publisher, none loaded (2026-12-31).** Charters: Medicaid's new adult group, Medicare by county, FEMA disasters, road deaths, small-business loans and crop insurance.
Files, years, sizes and keys were read from the publishers' own files; what could not be confirmed is marked `unverified` (the size of FEMA's flood policy file; most terms pages).
A charter with status `researched` needs no field list until its loader is written (`tests/test_field_checklists.py`).

**The field list of the state data now covers the whole copy (2026-12-31, issue 444, CLO-329).** The operator asked whether fields had been dropped. No decision says so, but
25 of the 38 OpenStates tables with data were never loaded: the check of 2026-12-16 compared only the 13 linked tables and reported 133 of 133 columns. 11.9 million
votes with a printed name and no identified person were skipped, and 17 places named in the list did not exist. The list now names all 84 tables of the copy; a new month
with a table or column it does not name is refused, and a test holds every named place against the models. Tried on the real copies of July and December: 24 of the 25 waiting tables
compared, all described. No data moved. Next: offices, names, links and contact offices of people. December has 4,074 fewer links of people than the older copy, so the loader keeps both.

**Second study: the $10,000 cap on state and local tax deductions (2026-12-31, `CLO-355`; no schema change).** [The note](research/2026-12-31-state-tax-deduction-cap.md) fixes its method first. Federal tax fell from 2017 to 2018 also in the
districts that used the deduction most, but less than elsewhere (1.1 against 1.5 points of income). 10 of the 12 Republican no votes came from the top fifth of Republican districts by use.
- Missing: IRS district data of 2017 is published but not loaded, and is the only year before the law. Its income classes are written as words (CLO-356).

**The four median ages of 2000 are accepted (operator, 2026-12-30), so the 2000 census can load.** In Summary File 1 of 2000, 454 median ages of 418 area rows are printed otherwise in a state's file than in the national file, all in tables `P013` and `P013A` to `P013I`
and all one of four pairs (32.1/32.0, 32.6/32.5, 16.2/16.1 and 0.5/1.0; state first). The national figure is stored. `median_pairs` in `inventory/census_2000.yaml` names them; any other pair, table or part still stops the load. All 39 parts were compared on 2026-12-29.

**A quarter of the hearings had never been loaded (2026-12-30).** Compared with GovInfo's own lists, 10,996 of 46,719 hearings were missing; laws, reports and House and Senate documents were complete except for the newest few.
- 1957-1987 (10,799): the loader started at 1990. They are scans: title, date, committee, members with BioGuide id and the PDF address can be loaded, the words cannot. The PDFs would be about 2.2 TB (206 MB on average in a sample of 30): **operator decision**.
- 1997 (100): one listed name without a record (`CHRG-105jhrg`) stopped the year. Such a name is now reported and the rest loaded.
- 2007 (65): the loader took at most 2,000 of a year. There is no such cut any more. The other 32 were added by GovInfo after our load; the weekly refresh now reads the list of every year (`refresh_all`).
- 20 hearings had GovInfo's "page cannot be found" page stored as their text. To be loaded again after the merge.
- The lists are kept as evidence, `govinfo-packages-complete` compares them with the database, and an unknown name in a list is an error. The build list starts House and Senate documents at 1862, as the live database already does.

**The words of Senate amendments (2026-12-30, `CLO-311`).** `load-amendment-words` cuts each Senate amendment out of the Congressional Record pages we hold and stores it in `core.amendment_words` (migration `d2f7a4c9e518`).
Until 2002 one page holds up to 245 amendments; the printed number separates them, in the four layouts the Senate uses. No name is matched.
- Read-only trial on the live files (nothing stored yet): of 12,145 linked amendments of 1995-2002, 90 are not found (0.7%); of the 116th Congress 1 of 2,737; of the 118th 37 of 3,362, 34 of them on pages we do not hold.
- Right start: the recorded sponsor is printed beside the number in 11,393 of 11,435 testable texts (99.6%); the others seen are mostly misprinted names. The sponsor only tested the result.
- Right end: a scan for another amendment's heading inside a text found about 30 run-ons, nearly all below a misprinted heading (`AMEMDMENT`). Those spellings are now read; 3 or 4 of 12,743 texts still run on, and `doubtful` marks 41 texts, most of them harmless.
- Kept visible: a second text that differs is a further entry, a text shared by a group says so, and an amendment without words keeps an empty row. House amendments are left out, because the Record prints another number for them.
- Check `amendment-words-complete`; the weekly refresh runs the loader after the addresses.

**GovInfo's own list of the Congressional Record leaves issues out (2026-12-30).** Seven Senate amendments of 31 May 2023 had no text: that day's first issue (volume 169, number 93, 177 items) is served by GovInfo but is on none of its lists, so `congressional-record-complete` could not see it.
- All 6,064 held issues were read for the number printed in them. Three missing ones are served and now loaded: 2023-05-31 (169/93), 2025-01-03 (171/1), 2026-01-03 (172/1). They are named in `UNLISTED`, so a rebuild loads them too.
- Seven numbers were not found under any name we know: 143/138 (1997-10-07), 146/40 (2000-04-04), 163/22, 171/206, 172/6, 172/18, 172/59. Named in the charter and in the check.
- Each issue now keeps its volume and number, and the new check `congressional-record-numbers` reports a break in the sequence. A backfill reads the numbers of older issues from our own files.

**153 bill texts were in neither of our two sources (2026-12-30).** Compared with GovInfo's lists. 47 belong to the 105th-112th Congress but are listed under 2013, where the text loader stopped. 106 of the 113th-119th belong to 52 bills; of one version of each, 46 have no XML at GovInfo, for example the bills that rewrite a title of the U.S. Code.
- `backfill-govinfo-collection --collection BILLS` now reads every year. From 2013 on it loads only what `sync-bill-text` has not brought as XML, and waits 14 days, because a new text may still get its XML. It refuses when the XML of a Congress is not loaded.
- `govinfo-packages-complete` covers the bill texts of all years, from either source.

**Plain bill texts are taken only after the XML is complete (2026-12-30).** The guard of #434 accepted a Congress as soon as one XML text was loaded, so on a fresh install a partial `sync-bill-text` (one bill type, or interrupted) would have led to bills stored twice. It now compares the year's list: more than 2% (and more than 40) without XML is an error that names the command to run. The live database was complete and took exactly the 153 texts.

**All hearings GovInfo lists are loaded (2026-12-30).** 1957-2026: 46,719 listed, all held except `CHRG-105jhrg`, a listed name without a record. `govinfo-packages-complete` finds nothing missing among the 370,130 listed laws, reports, documents, bill texts and hearings. The check had stopped at its time limit of a minute: it unpacked a whole list again for every name on it. It now reads each list once (24 instead of 156 seconds).

**Days with two issues of the Congressional Record were never loaded (2026-12-30, `CLO-311`).** GovInfo names the issues of such a day `CREC-2018-01-03-v164` or `CREC-2022-05-11-i79`. The reader skipped every name it did not know, without a word.
Found while looking for the pages of missing Senate amendments: 20 session days were not held at all (most opening days since 2012, and days such as 2022-05-11 and 2023-05-31), and one of the two issues of 2023-01-04 and 2023-11-14.
- The reader takes these names, and an unknown form is now an error. 41 issues are to be loaded; `CREC-2025-03-11-i45` and `-i46` are left out, because `CREC-2025-03-11` holds both (compared page by page).
- Two issues of a day can print the same page (the Daily Digest); the first stays unless the other is fuller, so a rerun changes nothing.
- GovInfo's list of each year is kept as evidence, and the check `congressional-record-complete` compares it with what is loaded. 2000-04-04 is not on GovInfo's list, although both chambers met: a publisher gap.

**Amendments that Congress.gov links to a page the Record does not have (2026-12-30, `CLO-311`).** On ten days between 2000 and 2026 the linked page name is not in GovInfo's issue; the amendment stands on another page of that day.
- `load-amendment-words` now looks for the number in the issues of that day (`on_linked_page` is false then). Read-only trial on the live files: 42 more amendments, 34 of them of the 118th and 119th Congress.
- "SA 2414." at the left edge of the page is read as a heading, but not one quoted in a note on a correction; a line of the day's list that crosses two printed pages is no longer taken for a text.
- A page of the Record loaded without its text no longer replaces the stored page of the other issue of that day.

**Voting districts with a backslash in their name (2026-12-30, `CLO-316`).** The first load of the 2020 voting districts stopped on 40 areas of Missouri, joined districts such as `JOPLIN 1 \ JOPLIN 8`.
The loader refused every backslash, because PostgreSQL's bulk load takes it for a control character. It now writes such names safely and keeps them as printed.
- `mart_law_margin_number` (#422) is on the live database since 2026-12-30, 04:23 UTC, and its tests pass.

**Numbers of the laws of 1901-1950 (2026-12-30, `CLO-322`).** GovInfo gives these laws no number; the volumes print it in the margin. `mart_law_margin_number` reads it from the scanned text.
- 39,509 of the 39,676 laws without a number have a readable one: 38,283 are marked `fits`, 507 `out_of_order` and 719 `used_twice`. The Social Security Act is 74-271, the National Labor Relations Act 74-198.
- Tested against 304 laws that later laws cite by number, Congress and date: of the 295 marked `fits`, 294 have that number on that date. The other, 79-301, is cited for February 16 and printed for February 18, 1946.
  The misread ones, such as 835 for 535, are marked. Few private laws (21) and few laws from before 1921 (5) are among the 304.
- `core.law_document.law_number` stays empty for them, because these numbers are read from scans. Until 1907 each session began again at 1, so there the table gives the session and no `74-271` style number.

**The 2020 voting-district counts stopped on an address that does not exist (2026-12-29).** The list of files put the API's two table lists under the file server (`www2.census.gov/api.census.gov/...`), so `download-census decennial_pl` ended with a 404
after 18 minutes of downloading. `decennial_pl` now names the server in each path, as the 2000 and 2010 lists do, and a test reads every address in `inventory/census_files.yaml`. The counts are not loaded yet.

**The table of lobbying reports and bills builds in 22 minutes and reaches back to 1999 (2026-12-29).** `mart_lobbying_bill_links` was last built when only the reports of 2024-2026 were loaded, and held 289,805 links. With all 1.9 million
reports its query did not finish in 2 hours 12 minutes: to save a sort, PostgreSQL walked all 12.5 million documents in the order of their IDs. The citations are now taken out first (`materialized`), so only the lobbying reports are read.
On live data the query gives 2,891,594 links, 2,844,002 of them to a bill we hold.

**Four bills no longer count as the law of another bill (2026-12-29, `CLO-322`).** GovInfo's files of 109 H.R. 5441, 110 H.R. 6124, 110 S. 2499 and 119 H.R. 766 name 107-295, 106-246, 108-173 and 119-120, but the text
of each of these laws names another bill (107 S. 1214, 106 H.R. 4425, 108 H.R. 1, 119 S. 766). The loader now leaves out what `inventory/bill_law_errors.yaml` lists; the publisher's words stay in `core.bill_source_record`.
`laws-one-bill-per-law` finds exactly these four on live before the fix. After the merge their four rows in `core.bill_law` are deleted.

**The texts of amendments since 2003 are nearly all missing, not 9,718 (2026-12-30, `CLO-311`; no schema change).** GovInfo's bill files count an amendment's texts, but for older Congresses the count is 0 where there is a text: of 60 random
amendments of the 108th and 113th Congress marked 0, Congress.gov had one for 59; for the 119th the count was right (34 of 34). `sync-executive-business amendment-text --congress N` asks Congress.gov for the text addresses of every amendment since the
108th and stores them in `core.amendment_text`; the other rows still come from the bill files. An amendment without a text is remembered and asked again only after an update. `refresh-congress` runs it for the current Congress; check `amendment-texts-asked`.
The addresses name pages of the Congressional Record: of the 1,172 pages named for 1995-2002, 1,167 are held. One page can hold many amendments; cutting out one amendment's words is not done. Not loaded yet.

**State bills of December, the U.S. Code, corrected laws and regulations, and the 2020 local maps are on live (2026-12-29).**
- **State legislatures (`CLO-294`):** all 56 states and territories are promoted from the December copy (`data-2026-12`): 1,504,682 bills and 1,213,044 roll calls read. New since
  the last copy: 11,628 bills, 43,016 roll calls and 2,242,944 member votes (the report calls these `upserted`, but they count new rows only). 25 states end as
  `partial` for one reason: 53 politicians have two or three records each (110 in all). None of these records voted in the same roll call as its twin. In 52 cases OpenStates' own IDs link every record; Shawnna Bolick
  (Arizona) is linked by social media accounts only. No record is merged before the operator decides.
- **U.S. Code (`CLO-323`):** 45 editions in 2,550 files, every year from 1994 to 2025 and 13 releases; `us-code-complete` passes.
- **Laws (`CLO-322`):** the 24 volumes with a listed law were deleted and read again. No number stands for two laws any more (`laws-one-law-per-number` passes). `laws-numbered-without-gap` and `laws-of-bills-have-text`
  still name 119-155, 119-163 and 119-164, which GovInfo had not published.
- **Regulations (`CLO-321`):** the eight volumes of `#413` were deleted and read again; `cfr-editions-complete` and `cfr-text-accounted` pass.
- **2020 maps (`CLO-316`):** 211,723 towns, school districts, urban areas, tribal areas and voting districts; `local-area-maps-complete` passes.

**The U.S. Code, now and in every year since 1994 (2026-12-29; migration `a7d2e9c4b1f6`; [guide](datasets/uscode.md)).** `research-db sync-us-code` loads the current
Code, the 12 earlier releases still offered, and 32 yearly editions: 1,561 titles, 1,695 pages of text, 138 of them appendices such as the federal court rules.
- In test databases three releases and the editions of 1994, 1995, 1996, 1998, 2001, 2010 and 2024 loaded in full, with no character unaccounted for; a second run of 2010 stored nothing twice. The newest and the oldest release were loaded again with the final code.
- A first version missed every appendix, and took titles 12, 13, 14 and 51 of 2010 for PDF only. GovInfo's own record misleads twice: its checksums are wrong for all 138 appendices,
  and it does not name text that its zips hold. The list inside the zip decides now, and a title without a sound whole page is taken in its chapters.
- Still missing: 47 PDFs of 1994-2005 that the record lists without a name, mostly appendices; and titles that GovInfo leaves out of some years, such as 7, 28 and 39 of 1994.
- 84,376 of the 93,803 sections that the Code cites are found by their address in the current release. The others were looked into on 2026-12-30, counted anew by section (8,550 of 64,606): about two thirds are repealed, moved or left out since, and some 600 links are cut short by the publisher; see the [guide](datasets/uscode.md).
- On live since 2026-12-29, 19:52 UTC; see the entry above.

**Laws, regulations and older bills (2026-12-29).** The loaders of the Federal Register (#388), the CFR (#389) and the laws since 1789 (#390, headings corrected in #398) are on main
and load one after the other. `link-bill-laws` recorded 2,076 laws of the 94th-97th Congress and, after #394, 51 more of the 97th-107th whose last action was a later one.
Two public laws of the 94th are still without a bill. The Federal Register is loaded: 1,015,744 documents, the publisher's own total. The census of 2010 (#399) and the voting districts of 2020 (#393) load again when the `disk` queue is free.

**The bill page shows who lobbied on a bill (2026-12-31, `CLO-328`; no schema change).** The tab "Who lobbied" counts every report, client and firm of the bill and names the 50 clients and 50 firms with the most reports.
Before, the page listed at most 50 reports, named nobody, and gave 50 as the number: H.R. 5376 of the 118th has 2,495 reports for 458 clients. Where the same number became law in one of the two Congresses before,
the tab says how many reports do not state the Congress they mean. It reads `posted_on` and `earlier_law_congress`, so `mart_lobbying_bill_links` must be rebuilt first.

**Lobbying reports are no longer linked to bills that did not exist yet (2026-12-31, `CLO-328`).** The Congress of a bill named in a lobbying report is taken from the year of the report,
but reports go on naming the bills of the last Congress: 2,495 reports of 2023-2024 that say "H.R. 5376" were linked to the "Share the Savings with Seniors Act" instead of the Inflation Reduction Act.
Read on 5,545 reports (33,788 links): 674 links (2.0%) led to a bill introduced after the report was posted, and in none of the 360 with a comparable title was the linked bill the one named.
`mart_lobbying_bill_links` v3 no longer links those (`introduced_after_report`). `earlier_law_congress` marks the links whose number became law in one of the two Congresses before: 142 of the
1,327 with a comparable title were wrong (10.7%), against 1.9% of the others. They stay linked, because most are right. Nothing is moved to the earlier bill: that would need its own measurement.
The dbt test `lobbying_links_possible` guards the rule at every rebuild. The live table has the new columns after its next rebuild (about 22 minutes).

**The law tab lists regulations that cite a section the law created (2026-12-30, `CLO-318`; no schema change).** Few regulations name a law; most cite its sections of the Code. The Inflation Reduction Act had none and now has 2, the Affordable Care Act 22 by name and 20 by section.
- Their rules are deliberately not counted. Of 258 rules reached this way for the Inflation Reduction Act, 254 change 26 CFR part 1, and most of a sample read for five laws had nothing to do with the law.
- Left out: sections the law only amended, ranges ("42 U.S.C. 7401-7521" takes in sections made decades later), notes under a section, which can come from another law, and parts that cited the number before the law ("26 U.S.C. 6056" in 27 CFR 22 is an older section). All 39 regulations listed for 107-204, 111-148 and 117-169 were read.

**145 bills of 1973-1976 were missing, and every vote that names a bill is linked but two (2026-12-31, `CLO-330`).** Measured by looking for skipped bill numbers: the 93rd Congress lacks 81 bills and the
94th 64 (all S.). Each has a failed download of 2026-12-26 (HTTP 520 from Congress.gov, tried once); two of them answered on 2026-12-31, so `research-db sync-congress-bills --congress 93 --congress 94` should
bring them back. The new check `bills-numbered-without-gap` finds them. From the 95th to the 107th no number is skipped; from the 108th on, 54 of the first 20 H.R. numbers are, which look like the numbers kept for House leaders (not checked
with the publisher). Votes since 1989: the ones without a bill are nominations, treaties, journal votes, quorum calls, adjournments, Speaker elections, impeachment motions and four vacated votes.
Only Senate votes 1 and 8 of the 106th Congress name a resolution (S.Res. 16 and 30) and have no link.

||||||| parent of 0f19bf66 (Do not link lobbying reports to bills introduced after them)
||||||| parent of f6e510d1 (Check that no federal bill number is skipped)
**The bill page shows the words of Senate amendments (2026-12-30, `CLO-311`).** On the timeline, an offered Senate amendment since the 104th Congress opens to its words from `core.amendment_words`, asked for one at a time and cut at 20,000 characters, with a link to the page of the Record.
It says when no words were found (the issue of that day does not show them, or was not held), are not in the database, stand for a group, or may run on. The same from `/api/senate-amendment/{congress}/{number}/words` and the tool `get_amendment_words`.

**The bill page shows what a law changed (2026-12-30, `CLO-318`).** For a bill that became law: the sections of the current U.S. Code whose credit names it, the regulations whose authority line names it, and the rules since 1994 that change those regulations.
`/api/law/{number}` and the tool `get_law_effects` give the same. Rules that rest on a law only through a Code section are not counted, and the page says so: the Inflation Reduction Act has 134 sections and no regulation that names it. No new table.

**Two data checks ran out of time instead of answering (2026-12-30).** `nominations-complete` now counts the nominees once (11 seconds before, under 1 now). `newest-action-first` reads the actions of 170,704 federal bills once and is marked slow, so it runs weekly;
before, it did not finish in 4 minutes. Both pass on live. It first named three amendments (97 HAMDT 824 and 825, 114 HAMDT 480): their order is right, but Congress.gov dates a summary line (code 71000) a day late, so the check leaves that line out.

**72 report cards were missing (2026-12-30, `CLO-318`; no schema change).** Voteview gives a member who changes party a second number, and the loader leaves such rows without a person: 98 rows of 37 members since 1973, all with a BioGuide ID we know.
`stg_voteview_members` finds the person by that ID (on the 50,806 linked rows that print one, it never names someone else). The card gains 72 seats, among them Van Drew 117-119 and Kiley 118-119, loses none, and six members move to the party
of most of their votes. `also_listed_as` names the other party, and the report and the explorer say so. The five delegate rows with state `XX` get their territory. Three listings of one or two votes stay without a card. `core.voteview_member.person_id` is still empty for these rows: the loader's rule is separate work.

**The U.S. Code's sections lead to their laws before 1957 too (2026-12-30, `CLO-318`; no schema change).** Credits name these laws by date and chapter, so `mart_code_section_law` left them out; it now finds them in `core.law_document`.
- On live data in session-only tables: 2,542 of 2,567 cited acts found, 18,107 new links, 13,478 sections with an older law, 4,286 of which had no law before. The page printed in the credit lies in the matched law's volume for all 13,374 links that print one.
- New column `role`: `parent_act` marks an act to which a later law added the section, such as the Social Security Act of 1935 for Medicare's drug benefit. `public_law` may now be empty.
- `mart_authority_citation` finds 75 more public laws by their number in the margin (1908-1950). A number printed beside a page of another volume stays `not_found`: "Pub. L. 74-210, 50 Stat. 525" means 75-210.
- GovInfo cites the act of June 25, 1910, ch. 406 as 39 Stat. 834; the Code gives 36 Stat. 834. Take a law's volume from `core.law_file`.

**Rules are linked to the laws they rest on (2026-12-29, `CLO-318`; no schema change).** Five new views take apart the authority lines of the CFR, 1996 to 2026: 20,918 different lines, 117,480 rules and 74,134 proposed rules since 1994 lead to a section of the U.S. Code,
a public law or an executive order. `mart_code_section_law` leads from a law and its bill to the sections it wrote, and so to the rules. Method, checks and limits: [Federal Register guide](datasets/federalregister.documents.md).

**Research: early cosponsors of the other party (2026-12-29).** [Bills with one within 30 days became law 4.4% of the time, the others 0.9%](research/2026-12-29-early-cosponsors-and-passage.md), 2003-2024, in every Congress and chamber; timing does not explain the gap. Not shown to be a cause.

**Rules by agency and year (2026-12-29, `CLO-318`; no schema change).** `mart.mart_agency_rulemaking_year` counts what each agency published in the Federal Register since 1994. Of 197,836 rules and proposed rules, 1,730 name a public law in title, abstract, action or dates, so rules
will be linked to laws through the authority lines of the CFR once it is loaded.

**All laws since 1789 are loaded, and 38 wrong numbers are put right (2026-12-29, `CLO-322`).** 148 of 148 files (`laws-complete` passes). GovInfo gives 23 public and 15 private laws a wrong number, such as 103-800 for 103-300, so 33 numbers stood for two laws and
`core.public_law` could show the wrong one (100-499, 102-238, 103-58). The true numbers are a reviewed list with evidence (`inventory/law_numbers.yaml`): 14 by the bill printed in the margin, 23 by their place between two laws, 1 by its title. The publisher's number stays in `printed_number`.
Really missing at the publisher: 84-120 and 84-468 to 84-484. After the merge the 24 volumes with a listed law, and the eight volumes of regulations of `#413`, are deleted and read again from the kept files. Laws of 1901 to 1950 print their number in the margin; using it is separate work.

**All 31 editions of the Code of Federal Regulations, 1996 to 2026, are loaded (2026-12-29, `CLO-321`).** Each holds as many volumes as GovInfo lists (`cfr-editions-complete` passes) and every character is accounted for. 94 of 6.2 million
sections had no number. In the publisher's files the number is empty in all of them; 8 print it in the heading (such as 38 CFR 3.1705 in 2014), and the reader now takes it from there. The others are notes on authority, tables and links to amendments, so `cfr-text-accounted`
now fails for a number that was printed and missed, or for more than 1 in 1,000 sections of an edition without one.

**The 1997 Code of Federal Regulations is whole (2026-12-29, `CLO-321`).** GovInfo's zip holds volume 7 of title 21 twice, once as `CFR-1997-title21-vol.xml` without its number. The loader called the edition incomplete. It now compares
such a file with the others: an exact copy is reported as repeated and left out, anything else still stops the edition from being complete. Editions 1998 to 2026 are loaded.

**The daily Congress refresh survives a file that GovInfo rebuilds mid-download (2026-12-29, `CLO-292`).** One bill-status zip came one byte larger than GovInfo had stated, which failed the whole refresh. The two bill loaders now ask
GovInfo again and fetch up to three times before they stop. Also done: amendments of the 97th Congress onward keep their notes (`CLO-311`); six rows of the 104th and 105th were filled from the kept files.

**Older amendments keep their notes, and one without a bill (2026-12-29, `CLO-311`, migration `b6e1d9a3c852`).** Congress.gov prints a link to the printed text on S.Amdt. 1 and 2420 of the 105th Congress; such notes
now stand in `core.bill_amendment.metadata`. It lists S.Amdt. 4204 of the 107th with a date and no bill; that record is stored and marked `names_no_bill` instead of refused. After the merge: rerun the
107th, and fill the two notes from the kept files.

**The report card is on the explorer's member page (2026-12-29, `CLO-318`).** A Report Card tab for every Congress served, also `GET /api/report-card/{bioguide}` and the assistant tool `get_member_report_card`; labels and caveats come from `member_report.py`, so the page and
the printed report agree. The member page now lists the newest 50 sponsored bills (it took 50 at random), finds recent votes in the last Congresses only, and names a section that ran out of time instead of failing. Still slow for long careers while loads run: sponsored bills need an index on `core.bill_sponsorship (person_id) WHERE role = 'sponsor'`.

**Maps of towns, school districts, urban areas, tribal areas and voting districts, 2020 (2026-12-29, `CLO-316`; not on the live database yet).**
- `load-boundaries --package local-areas --year 2020`: 209 files. Tried in full on a throwaway database: 211,723 areas, every shape valid, a second run changed nothing.
- Every area that the 2020 census lists has its map, except Laplace, LA: the corrected file of Census puts it into New Orleans. `local-area-maps-complete` checks this. Voting districts
  can be compared once the 2020 redistricting files are loaded; Census has no voting-district file of California, Hawaii and Oregon.
- A reservation and its trust land are two shapes with one code and become one boundary with the name of the reservation. These areas now have names; `research-db resolve` shows them.

**The member report card (2026-12-29, `CLO-318`; no schema change).** `mart.mart_member_report_card` holds the [eight measures the operator approved](research/2026-12-29-member-report-card-measures.md) for every member since 1973, beside the middle member of the same chamber, party
and Congress, never ranked; `research-db member-report BIOGUIDE` prints it first. The voting profile (v2) no longer scores independents against each other and names the delegates' territories; the legislative profile (v2) counts laws by the action codes. The build itself tests the comparison rules (`dbt/tests/member_report_card_rules.sql`). Misconduct cases wait for a legal review.
Delegates and resident commissioners have a card for every Congress they served since 1973 (141), read from their published terms where Voteview does not list them.

**The timeline is on the explorer's bill pages (2026-12-29, `CLO-318`).** It is the first tab for federal and state bills, with a filter per kind of step and a CSV download; also `GET /api/bill-timeline/{bill_id}` and the AI tool `get_bill_timeline`.
It replaces the old lists of actions, which stopped at 100. A missing report view now answers with the command that builds it.

**Checks that failed for no fault of the data (2026-12-29, `CLO-292`).**
- Poverty and income of 1997, 2006 and 2008 are loaded: three small files that Census had refused came on a plain retry, except `est06-ma.txt`; the national file of 2006 holds Massachusetts.
- `nominations-complete`: Congress.gov gives several positions of PN33, PN910 and PN1047 (97th) and PN166 (107th) one shared list of people, so its count beside a position is not the length
  of its list. The 17 cases are named in the check with their exact numbers; the kept replies show that every list is held in full. A person can therefore stand under more than one position there.
- `executive-business-complete`: Congress.gov counts three treaties twice (108th, 109th, 110th Congress). Only the amendments of 1981-2002 are still missing, and they are loading.
- `economic-indicators-complete` reads its table once (0.4 seconds, it ran out of 60). `bls-periods-match-list` runs survey by survey; `statistics-years-complete` and `epa-sdwa-complete` have the
  long time limit of the weekly run. `unemployment-adds-up` (Michigan, July 1998) and `trades-after-filing` stay: they show what the publishers printed.

**The 2020 redistricting files are named one by one (2026-12-29).** `download-census decennial_pl` stopped twice at the folder page of Iowa, the second time with 20 seconds between requests, so the pace was not the cause: Census's site refuses that
one page and gives the file in it. The catalog names the 53 files as the parent folder and the folder pages show them, and the refused page is no longer asked for. If Census ever refuses a file, the download still stops and says so.

**An index for the bills a member sponsored (2026-12-29, `CLO-325`, migration `f4c8b1d6e903`).** The member page read every cosponsored bill to find a member's own. Before: 151 ms and 27,476 pages with the
data in memory for N000147, 6 to 15 seconds from disk while loads run. The index holds sponsors only, with the bill, and is built beside running loads.

**Legislative audit, and views of how far each bill got (2026-12-29; branch `feat/research-views`, no migration).** `mart_federal_bill_progress` (one row for each of 382,777 federal bills since 1973), `mart_policy_area_progress` and
`mart_member_bill_progress` read the official action codes. Audit, gaps, first findings and next tasks: [legislative audit](research/2026-12-29-legislative-audit-and-first-findings.md).
- 2,076 laws of 1975-1982 were not in `core.bill_law`; `link-bill-laws` added them the same day, and the new check `laws-recorded` finds none left. Another 51 (97th-107th) are out of reach of `link-bill-laws`, which reads only a bill's last action.

**A timeline of any bill (2026-12-29, `CLO-318`; no schema change).** `mart.mart_bill_timeline` puts a bill's actions, recorded votes, amendments, texts, summaries and cost estimates in date order, federal and state. It is a view, so it is always current;
H.R. 5376 of the 117th (472 steps) was read from live in milliseconds. Known gaps: the actions of amendments since 2003 appear when their load ends (until then only the last one); state documents have no dates and are left out.

**Amendments since 2003 get their actions, votes and cosponsors (2026-12-29, `CLO-311`; no schema change).** `sync-billstatus` read only the heading of each amendment. It now also stores the actions with the roll calls they name and the cosponsors, and fills
them in for bills already loaded, from the kept files, without a download. In the current files: 68,314 amendments, 203,667 actions, 28,188 of them votes, 64,625 cosponsors, none without an action or a BioGuide ID. Live is filled per Congress after the merge.
Amendments of 1981-2002 were put in the `congress` queue on 2026-12-29 and wait for the backup. Still missing: the addresses of 9,718 amendment texts since 2003, which only Congress.gov has.
`mart_amendment_votes` now also reads a roll call that the publisher prints only in the action's text (78 votes, 74 of them of September 2017 on H.R. 3354), when the printed tally equals the recorded one.


**Any BLS series can be searched and charted (2026-12-26, migration `d5b9e7c1a264`; branch `feat/bls-explorer`, follows the BLS tables).** `research-db series`, the web explorer and the AI tools search the titles of all surveys up to 70,000 series and
read any series by ID. Where a survey prints no titles (job openings), the meaning of its codes stands in. Before `load-bls` has run they show the nine series of `bootstrap bls-core` as before.

**One line of schema changes again, matching the live database (2026-12-29, migrations `d4a9e1b7c302` and `e5b2f8c9a413`, `CLO-311`).** #335 and #377 each added a migration after `b5d0f3a2c948`, so `main` had two heads and its checks
failed; #384 put them in one line. Meanwhile live had been upgraded from uncommitted files and recorded `d4a9e1b7c302`, so `alembic upgrade head` from `main` stopped with "Can't locate revision". Both files are now in the repository with
their IDs unchanged: `d4a9e1b7c302` changes nothing, `e5b2f8c9a413` adds `acs_area_level_area_no_idx` for the check `area-tables-add-up` and repairs an interrupted build. Do not upgrade the live database from files that are not on `main`.

**Every BLS survey in one set of tables (2026-12-26, migration `c2f8a6d4b139`, [ADR 0016](adr/0016-bls-time-series-tables.md); not loaded live yet).** `research-db load-bls` fetches the 66 surveys of BLS's bulk files (prices, jobs, wages,
injuries, productivity, time use), keeps them packed, and replaces a survey as a whole after comparing every stored row with the files. [Guide](datasets/bls.time_series.md).
- Trials on the test server: national employment 8,426,063 values since 1939, consumer prices 1,780,788 since 1913, job openings 629,650. 63 of the 66 surveys load and equal their files (the six large ones: 135 million values in 1.3 GB). Eleven of the old ones
  needed their columns named by hand (`inventory/bls_surveys.yaml`). The three largest injury surveys (`ca`, `ch`, `cs`) are first loaded live.
- BLS wants a contact address: `BLS_CONTACT` in `.env`. It is sent to BLS alone.

**Data.gov v4 rate-limit hardening, inventory drift cleanup, and provider rate-limit audit (2026-12-28, `CLO-312`–`CLO-315`).**
- **`scripts/discover_datagov.py` (`CLO-312`):** added `.env` auto-loading for `KEY_ENV_ORDER` keys (never prints values), polite pacing (`--delay`, default `1.2s`), and exponential retry backoff (`--max-retries`, default `3`) honoring `Retry-After` on HTTP `429` / `5xx`. Added 4 offline unit tests in `tests/test_discover_datagov.py`.
- **`inventory/sources.yaml`:** merged duplicate `fbi` provider entries into a single provider containing both `fbi.crime_agency` and `fbi.crime`.
- **`inventory/dataset-roadmap.yaml`:** updated verified live datasets from `planned` to `loaded` (`census.tiger.puma` 2,487; `census.tiger.tract` 85,528; `census.tiger.block_group` 242,747) and `partial` (`epa.tri` 2025 Basic Plus 523,578 rows, 1987–2024 queued).
- **Provider HTTP rate-limit audit (`CLO-313`):** 5 files use `PacedClient`/`Retry-After` (`census`, `congress_bills`, `courtlistener`, `paced`, `senate_lda`), 15 retry on `429` without honoring `Retry-After` (including `govinfo*.py`, `congress_api.py`, `census_acs.py`, `fbi_cde.py`, `fred.py`, `house_fd.py`, `senate_efd.py`, `usaspending_geography.py`), and 22 have no explicit 429/backoff logic. Follow-up tasks created in Linear: `CLO-313` (standardize rate limits via `paced.py`), `CLO-314` (`doctor`/CI duplicate-provider & roadmap-vs-db checks), `CLO-315` (PostGIS `3.6.4 -> 3.7.1` core proc upgrade).

**OpenTelemetry bridge (ADR 0013 Stage 3), 19 HTTP providers instrumented, shared `insert_ingest_run` helper, and CBO/anchor PR fixes (2026-12-28).**
- **OTel bridge (`src/opendiscourse_research/otel.py`, `spans.py`, `pyproject.toml`):** added free/Apache 2.0 optional `otel` extra (`opentelemetry-api`, `opentelemetry-sdk`, `opentelemetry-exporter-otlp-proto-http`). When installed and `OTEL_EXPORTER_OTLP_ENDPOINT` is set, every `spans.span`, `spans.traced`, and `spans.record` call mirrors automatically to OpenTelemetry using redacted attributes (host only for HTTP, never bound SQL values). Zero overhead/dependency when unconfigured; PostgreSQL `ingest.span` stays primary. Added `spans.flush_partial(command_id)` with `ON CONFLICT DO NOTHING` so long-running commands can checkpoint spans safely before exit.
- **HTTP provider telemetry sweep:** wrapped all 19 remaining raw `httpx.Client(...)` providers (`cdc_mortality`, `cdc_places`, `congress_bills`, `congress_legislators`, `doj_fara`, `epa_cases`, `epa_echo`, `epa_sdwa`, `epa_tri`, `fbi_cde`, `fec`, `govtrack_misconduct`, `house_fd`, `irs_990`, `nyc_open_data`, `senate_efd`, `senate_lda`, `usaspending`, `voteview`) with `telemetry.instrument(...)`.
- **Shared helper (`CLO-305`):** added `ingestion.base.insert_ingest_run(...)` so raw-psycopg loaders insert into `ingest.run` using the exact schema columns (`run_id`, `dataset_id`, `mode`, `status`, `parameters`, `code_version`).
- **PR #361 (`CLO-302`) & PR #362 (`CLO-299` / `CLO-303`) fixes:** registered `fact.epa_tri_facility_geography`, `fact.zip_geography_anchor`, and all 4 `fact.cbo_*` tables in `models/core.py` (fixing `test_alembic_check_detects_no_unmigrated_model_changes`); updated `AGENTS.md` to require `telemetry.instrument()` + `@spans.traced()`/`spans.span()` in new code; fixed CBO `year` fallback in `ingestion/cbo_open_data.py` and backfilled live DB (`demographic`: 644,470 rows, `long_term_economic`: 7,425 rows → **941,426 / 941,426 / 100.0%** with `period_year`).

**Database audit tool (`scripts/db_audit.py`), 37 PostgreSQL extensions live (`pg_stat_statements` active), and Linear/GitHub tracking created (2026-12-28, `CLO-308`–`CLO-311`, GitHub `#366`–`#370`).**
- **Extensions enabled live (9 → 37):** Added 15 built-in extensions without restart plus 13 PGDG/preload extensions (`age`, `first_last_agg`, `h3`, `h3_postgis`, `hypopg`, `periods`, `pg_partman`, `pg_repack`, `pg_stat_statements`, `postgis_raster`, `roaringbitmap`, `rum`, `tdigest`). `shared_preload_libraries = 'timescaledb,pg_stat_statements'` active after clean quiet-window restart (**CLO-309** Done, **#367** closed).
- **Live read-only audit (`scripts/db_audit.py`):** 749 GB DB; **0 `varchar`/`char` columns** (all 17,622 string cols are `text`); 4 compressed TimescaleDB hypertables; `fact.federal_award_year` is natively `LIST (fiscal_year)` partitioned (24 partitions, 127 GB); only 1 warehouse table lacks a PK (`fact.decennial_value`) vs 186 in `treasury`; 293 unindexed FKs (top largest are almost all `source_artifact_id`/`source_payload_id` provenance links); `fact.acs_bulk_estimate` (105 GB) has **0 dependent views**; `ingest.artifact`: 1,549,584 `loaded`, 30,744 `downloaded`, 918 `failed` (910 bills in Congresses 93/94/106), 54 `skipped`; `ingest.data_check`: **66 pass / 7 fail / 2 could_not_run / 2 not_loaded**.
- **Confirmed holes verified:** `core.amendment_action`, `amendment_cosponsor`, and `amendment_text` are all 0 rows; `census.decennial` 2000 SF1 genuinely has only **5/286** tables held (while `census.acs_5_bulk` 2021 5-year actually holds all **1,145/1,145** tables — the earlier `fail` result of `189` was stale). Full report: [2026-12-28 DB audit & extensions](research/2026-12-28-db-audit-and-extensions.md).
**CBO Open Data (`cbo.open_data`, `US-CBO/cbo-data`) loaded live — 1,007,074 rows across all 13 datasets / 83 CSVs (2026-12-28, migration `b5d0f3a2c948`, `CLO-299`).**
- Loaded via `uv run research-db load-cbo-open-data` (12s download + 47s load, SHA-256 retained artifacts, `raw_record` JSONB preserved on every row).
- **`fact.cbo_spending_account_projection`:** **65,648 rows** (**100%** with `tin`, `agency`, and `function_code`; **1,788 unique federal budget accounts**, FY2024–FY2036 across 3 vintages).
- **`fact.cbo_open_data_observation`:** **941,426 rows** across all 12 long-format datasets (1949–2056 across published vintages; `demographic` and `long_term_economic` `year` fallback backfilled to **941,426 / 941,426 / 100.0%** with `period_year`).
- Check `cbo-open-data-complete` **passed** live (`1 of 1 checks passed`).

**Anchor geography link layer live (`a4c9e2f1b837`) and `AGENTS.md` operating contract updated (2026-12-28).**
- **Anchor links (`fact.epa_tri_facility_geography`, `fact.zip_geography_anchor`):** Alembic `a4c9e2f1b837` applied live; `scripts/link_anchor_geographies.py` ran in 1m18s using latest `core.geography_boundary` vintages (`county=2025`, `congressional_district=2024`, `zcta=2025`).
  - `fact.epa_tri_facility_geography`: **21,396** unique facilities — **21,395** matched via `point_in_polygon` (1 `missing_coords`), joining **523,567 / 523,578 (99.998%)** `fact.epa_tri_record` rows to exact `county_geoid` and `district_geoid`.
  - `fact.zip_geography_anchor`: **9,632** unique ZIP5 codes — **9,377** matched via `zcta_centroid_in_polygon` (255 `unmatched`), explicitly documented as approximate centroid links (never political district keys); joins **5,432 / 7,117** `fact.doj_fara_registrant` rows (**96.5%** of those with ZIPs).
  - New `inventory/checks.yaml` checks `epa-tri-facility-geo-linked` and `doj-fara-zip-anchor-linked` both **passed** live (`2 of 2 checks passed`).
- **Operating contract (`AGENTS.md`):** Updated with mandatory GitHub + Linear co-maintenance (`opendiscourse.com` / `P-CLO-1`), proactive data expansion, and 3 improvement recommendations per operator reply (at least 1 project-wide).
- **Previous PR #360 (`1d04e70`):** Data.gov Catalog API v4 discovery scanner + budget/spending docs merged to `main`; Linear `CLO-301` marked **Done**.

**`epa.tri` 2025, `doj.fara`, GovInfo XML backfills, and Data.gov v4 discovery infra verified (2026-12-28, migration `f3c8d1e5b726`).**
- **`epa.tri` (#357, #359):** 2025 Basic Plus loaded live (**523,578 rows**, 10 file types, `epa-tri-complete` passed). PR #359 (`5c37b5f`) fixed `artifact["artifact_id"]`, `--no-download` content-addressed ZIP lookup, and `inventory/sources.yaml` grouping; `catalog.dataset.provider_id` updated from `fbi` to `epa` for `epa.cases`, `epa.sdwa`, and `epa.tri`. **Next:** backfill 1987–2024.
- **`doj.fara` (#358, `CLO-296`):** loaded live in 20s (**225,158 rows**: 7,117 registrants, 17,822 foreign principals, 44,836 short forms, 155,383 documents; 15 shifted rows preserved verbatim in `raw_record`). `doj-fara-complete` passed.
- **GovInfo XML verified (`CLO-298`):** `CREC` 1994–2026 (`6,022 / 6,022`, 100%), `PLAW` 1995–2026 (`6,057`, 1 unavailable upstream), `CDOC` 1994–2026 (`3,629 / 3,629`, 2 unavailable upstream), `CRPT` 1995–2026 (`19,897 / 19,897`, 100%), `BILLS` 1993–2012 (`155,552 / 155,552`, 100%), `CHRG` 2024 (`934/934`) & 2025 (`852/852`, 1 new) parsed with 0 missing text. **Confirmed gap:** `core.amendment_action`, `amendment_cosponsor`, and `amendment_text` are all **0 rows**.
- **Budget & spending baseline verified live:** `fact.federal_award_year` **189,718,297**, `fact.government_finance_item` **21,256,693**, `fact.finance_history` **1,702,111**, `fact.school_finance` **487,470**, `fact.award_district_total` **94,304** (2008–2026), `treasury.published_table` **186 tables**, `core.bill_cbo_cost_estimate` **17,767**.
- **Data.gov v4 discovery infra:** confirmed legacy CKAN (`catalog.data.gov/api/3/...`) returns HTTP 404; added stdlib scanner `scripts/discover_datagov.py` + unit tests targeting `https://api.gsa.gov/technology/datagov/v4/search` with automatic OpenDiscourse join-key detection. Full write-up: [budget, spending & discovery architecture](research/2026-12-28-budget-spending-and-discovery.md).

**EPA Safe Drinking Water Act loaded live, data checks up to 62 pass / 0 timed out, tooling & Linear board active (2026-12-28, migration `d1a5e8c3f204`).**
- `epa.sdwa` loaded live in 28m50s (peak RAM 105.6 MB): **22,834,127 rows** across all 11 tables (`violations` 15,550,611; `site_visits` 2,532,428; `facilities` 1,562,433; `lcr_samples` 939,373; `geographic_areas` 579,080; `water_systems` 434,757; `service_areas` 423,195; `events` 415,525; `pn_violations` 391,114; `ref_ansi` 3,235; `ref_codes` 2,376). `epa-sdwa-complete` passed; DB grew only +5 GB (`714 GB -> 719 GB`). Fixes shipped in #350 (`Path`), #351 (`ingest.run` schema & `register_artifact`), and #352 (`retained_path`).
- `federal-reserve-complete` (#353): replaced per-series `CROSS JOIN LATERAL` with `GROUP BY release` `max(period_end)` scan; went from 60s timeout to 11.7s, passed live.
- `kept-files` (#354): `_sampled_files()` now hashes member bytes directly inside `metadata.copy_removed.same_bytes_in` ZIP archives instead of falsely flagging deduplicated loose copies missing; passed live (`acs5-2022-b27011` and `acs5-2022-b27022` verified intact inside `5YRData.zip`).
- Tooling & contract (#352): added `scripts/status.sh` and `scripts/new_connector.py`, added *Agent Proactivity, Free Tooling & Tracking* section to `AGENTS.md`, installed specialized global agent definitions (`data-connector-builder`, `data-quality-auditor`, `postgres-tuner`), pruned 11 clean merged worktrees, and connected Linear project `opendiscourse.com` (`P-CLO-1`: CLO-291 Done, CLO-292..295 active).
- Live `ingest.data_check` scorecard: **62 pass / 8 fail / 0 could_not_run / 2 not_loaded**. Scaffolded `epa.tri` (Basic Plus) in worktree `od-wt-epa-tri`.

**EPA federal enforcement cases connector (2026-12-27, migration `b8d3f1a6c294`; loaded live: 672,460 rows, `epa-cases-complete` passed).** `load-epa-cases` reads `CASE_ENFORCEMENTS.csv` (137,469 cases), `CASE_FACILITIES.csv` (206,078 links to `registry_id`), `CASE_PENALTIES.csv` (125,901 rows), and `CASE_DEFENDANTS.csv` (203,012 rows) directly from inside `case_downloads.zip` (~79 MB) via PostgreSQL `COPY`. Check: `epa-cases-complete`. Guide: [epa.cases](datasets/epa.cases.md).

**CDC NCHS mortality & tract life expectancy connector (2026-12-27, migration `c9e4a2b7d153`; not loaded live yet).** `load-cdc-mortality` streams `bi63-dtpu` (leading causes of death, 10,868 rows), `u6jv-9ijr` (weekly deaths by cause, 481,140 rows), and `5h56-n989` (life expectancy by census tract, 73,121 rows) from `data.cdc.gov` Socrata v3 exports via PostgreSQL `COPY`. Check: `cdc-mortality-complete`. Guide: [cdc.mortality](datasets/cdc.mortality.md).

**CDC PLACES local health outcomes connector (2026-12-26, migration `e5c9a3b7d142`; not loaded live yet).** `load-cdc-places --year 2025` streams official public-domain bulk CSV exports from `data.cdc.gov` for every U.S. county (229,298 rows), census tract (3,047,284 rows), ZCTA (1,171,563 rows), and place (2,150,438 rows), verifies every level's exact row count against SODA `$select=count(*)`, deduplicates measure metadata into `fact.cdc_places_measure`, and bulk-loads all 24 published columns via PostgreSQL `COPY`. Check: `cdc-places-complete`. Guide: [cdc.places](datasets/cdc.places.md).

**Senate stock trades backfill complete (2026-12-26).** `od-senate-trades-backfill` finished all years 2012-2026: 2,447 reports, 16,912 declared trades, 16,912 trade rows loaded; `senate-trades-match-count` passed.

**EPA ECHO environmental facilities connector (2026-12-26, migration `f6a1c8d3e924`; not loaded live yet).** `load-epa-echo` streams the official public-domain `echo_exporter.zip` (~429 MB ZIP, 2.17 GB `ECHO_EXPORTER.csv`, 133 columns) directly from inside the archive via PostgreSQL `COPY` into `fact.epa_echo_facility`, keeping typed identity, location, county FIPS, CD113, demographic, compliance, penalty, TRI, and GHG columns plus all non-empty values across all 133 columns in `raw_record` JSONB. Check: `epa-echo-complete`. Guide: [epa.echo](datasets/epa.echo.md).

**FBI Crime Data Explorer connector (2026-12-26, migration `a7c2e9f4b183`; not loaded live yet).** `load-fbi-crime` uses the official FBI CDE API (`api.usa.gov/crime/fbi/cde/`, reusing `CONGRESS_API_KEY` when `FBI_API_KEY` is unset) to load every U.S. law-enforcement agency (`fact.fbi_crime_agency`) and monthly state crime rates, clearances, counts, population, and reporting coverage (`fact.fbi_crime_monthly`, 1985-2025, 10 offense categories across all 50 states + DC). Check: `fbi-crime-complete`. Guide: [fbi.crime](datasets/fbi.crime.md).

**`stage.acs_pums_record` dropped (2026-12-26, approved 2026-12-23).** All preconditions met and verified before drop: (1) replacement loaded with all 1,706 files and 153,558,515 rows covered (proven 2026-12-25) and 90/90 original files matching registered checksums (`meta/pums-files-proof.log`: `PASSED 90 files, 0 bad`); (2) backup restore test passed (`meta/restore-drill.log`: `2026-12-26T10:34:37Z DRILL PASSED`); (3) off-server copy completed (`meta/raw-to-drive.log`: `2026-12-25T21:12:01Z COMPLETE`). Zero dependent views. Dropped with `lock_timeout = '10s'`; database size fell from ~901 GB to 626 GB.

**Congressional misconduct and disciplinary actions from GovTrack (2026-12-26, migration `c7e4b2d9a513`; not loaded live yet).** `load-misconduct` wraps `govtrack/misconduct` (CC0-1.0 public domain, approved by the operator on 2026-12-26): 515 historical cases and 1,266 dated institutional consequences (1789-2026), linked strictly through `core.person_identifier` (`namespace = 'govtrack'`, 515 of 515 matched against the live database). Every published field is stored in typed columns plus full `raw_record` JSONB; partial dates (`YYYY` or `YYYY-MM`) keep `action_year` and `action_date_text` without inventing a day. Checks: `misconduct-complete`, `misconduct-linked`. Guide: [govtrack.misconduct](datasets/govtrack.misconduct.md).

**Senate stock trades connector (2026-12-26, migration `d4b8e2f6a913`; not loaded live yet).** `load-senate-trades --year N` adapts the MIT-licensed `DMulajkar/Quantgress` pure-HTTP eFD flow (`providers/senate_efd.py`, zero extra HTML dependencies via stdlib `html.parser`) to fetch Periodic Transaction Reports from `efdsearch.senate.gov` (2012-present; 2,447 total listed on 2026-12-26). Retains every raw HTML page in `DATA_ROOT` with SHA-256 checksum and preserves every published column including `#`, `Comment`, and `raw_record` JSONB. Because eFD publishes no BioGuide or LIS ID, `person_id` stays `NULL` (`link_status = 'no_official_id'`) until a reviewed non-name-matching rule is approved. Check: `senate-trades-match-count`. Guide: [disclosures.senate_trades](datasets/disclosures.senate_trades.md).
**Voting districts of the 2020 census (2026-12-25, migration `d8a5c3e1b946`; not loaded live yet).** The redistricting file (P.L. 94-171) has race, Hispanic origin, voting age, group quarters and vacancy for voting districts and
their parts. `download-census decennial_pl --year 2020`, then `load-decennial --year 2020 --redistricting`, after the census itself. Everything it shares with the census, down to the block, has to be equal there and is not stored twice.
- Corrected in the guide: the blocks of 2020 do name their voting district (`vtd`), so every table for blocks can be added up to them. Hawaii names none, and Maine only part.
- New check `census-voting-districts-add-up`: every district equals the sum of its blocks.

**The 2020 census can be read for today's districts (2026-12-25, migration `b6e2d9c4f173`; not loaded live yet).** Census printed all 249 tables again for the districts of the 118th and 119th Congress and the state legislative
districts of 2022 and 2024, with their parts by county, town, place and tract. `download-census decennial_cd119 --year 2020`, then `load-decennial --year 2020 --congress 119`; both wait for the census itself, because every figure
of each state has to equal it. `fact.decennial_numbers` has a new last argument for the Congress; without it the answer is the census as before (level `500` is then the 116th Congress).
- Level `511` counts the people of each tract inside each district: an official weight for moving tract figures to districts. Nothing uses it yet.
- New check `census-new-districts-add-up`: 437 districts, and the people and homes of each state exactly.
- **Trial with all 52 real files of the 118th (2026-12-25):** 249 tables, 564,822 areas, 135,065,298 rows, every value equal to its file; 82 minutes and 4.7 GB. The districts of each state add up to the state in every table except
  `P13` and `P13A` to `P13I`, which are median ages and cannot be added. Connecticut, Illinois and New Hampshire each have an extra area `ZZ`, "Congressional Districts not defined", with nobody in it, so the files list 440 areas.

**Consumer prices and national employment can be found by their words (2026-12-25).** The nine BLS series in `fact.measurement` are now in `research-db series`, the API and the AI tools, as `bls:CODE:M`.
- BLS sends no titles or units, so `inventory/core_bls_series.yaml` now has them; numbers of people come out in full instead of thousands, and a month BLS did not publish says so (October 2025).
- `bootstrap bls-core` left out three of the nine unless asked for priority 2. They cost no extra request, so all nine now load by default.
- Left out on purpose: the FRED series (its terms are an open question) and `treasury.yield_curve`. The Federal Reserve's release H15, already searched, has its rates from 1 month to 30 years, but **not** the 6-week, 2-month and 4-month
  bills: those three are only in `fact.measurement`, where the 6-week rate also stands under two names (`1.5 Mo` and `1.5 Month`).

**The web explorer shows national series and Census figures (2026-12-25).** Two new filters, *National Figures* and *Census Figures*, lead to a page with a chart, the values, a CSV download and the publisher's files. A Census figure can be
compared across places, or followed for one place. Single years and five-year averages are separate charts, a year without a figure is a gap in the line, and margins of error are drawn. Code: `web/src/components/Figures.tsx` and `LineChart.tsx`.
- A series could be read up to 20,000 values; the daily federal funds rate has more, so the limit is now 100,000.
- A test fails when the built files in `web/static` do not contain the pages' requests, which is what a forgotten `npm run build` looks like.

**Census survey figures can be found and followed without SQL (2026-12-25).** `web/census.py` serves the area tables to `research-db census`, `/api/census/...` and four AI tools: find a figure by its words, find a place by name or
code, one figure for one place in every release held, one figure for all places of a kind. Live timings: under a second for each search, 0.03 s for a place's history, 3.6 s for all counties including the program's start.
- `fact.acs_area_value` has 867 pieces today. A join or lateral into it opens all of them (stopped after 50 s); keys looked up first and bound as values open one each. Any new query on it has to do the same.
- Negative markers never come out as numbers. Five-year averages and single years are separate lists. A line whose label differs from the newest release is pointed out, because tables change their lines and keep their number.
- `research-db series ID --csv` printed 25 values without saying so; it now prints all of them, and any shortened output says it is.
- Not done: the reports (`mart`) still use `census.acs_5` from the API for districts.

**National series can be found by their words (2026-12-25).** The national accounts and Federal Reserve tables were loaded, but only SQL could reach them. `web/series.py` gives one search and one reader for both:
`research-db series`, `/api/series/search`, `/api/series/{id}`, and the AI tools `find_series` and `get_series`. A series id is `bea:CODE:FREQUENCY` or `frb:RELEASE:CODE`; values come in full units with the files they were read from.
A new publisher is one entry in `SOURCES`. A search takes about 0.4 seconds on the live tables. Not done: the older `fact.measurement` series (FRED, BLS, Treasury) are not searched.

**Indexes for looking up one place or one document (2026-12-25, migration `a9c3e6f1d742`).** 143 foreign keys have no index that starts with them. Most should not: they lead to evidence and run records that are never deleted or
searched from that side, or their table is small (a lookup in `fact.measurement` takes 42 ms without one). Five got an index: `fact.business_pattern` by place (every year of one county read all 20 GB), the LODES
district tables by place (3) and `core.bill_document` by document; the smaller four took 2 to 3 seconds per lookup. `core.roll_call_bill_id_idx` is gone, because `roll_call_bill_idx` covers it. Which large indexes are never used
cannot be told yet: the server's counters started again with the crash of 09:20 UTC. Look again after a week of normal use before removing any.

**Loose Census copies removed, and the old survey table is fully covered by its proof (2026-12-25).**
- 2,304 loose table files of the five-year releases 2021-2024 (119 GB, removal approved by the operator) are gone. Each had been read and equalled a member of the four kept `5YRData` archives, and the archives on
  Google Drive have the same checksum as ours. The registry keeps every record, with the archive and member that hold the same bytes. 13 files that were not proven stay.
- `stage.acs_pums_record`: its own list of files and rows was compared with the proof. All 1,706 files and 153,558,515 rows are covered, by year and record type, with none left over. Not dropped yet: a restore test
  has to pass, and the copy of all original files on Google Drive has to finish.
- `docs/TAKEOVER-PLAN.md` was a day behind and still pointed at finished jobs; its state, order and running loads are rewritten.

**Congress.gov downloads now wait out a short outage (2026-12-25).** The nominations load stopped at 13:40 UTC after 22 minutes because one address did not answer: the client tried five times without
a pause, so an outage of a few minutes used up every try. Now each pause doubles: ten tries over about four minutes for a lost connection, five tries over 15 seconds for a server error (that can be
one page that never works, which bill loads skip and list). A 429 is still waited out by the shared turnstile. Both entry points use the same rule (`congress_api.congress_wait`).

**One free-space rule for every load (2026-12-25).** Seven loaders each demanded 300 GB free, which nobody with a smaller disk could meet, other loaders kept 1 to 100 GB,
some checked nothing, and `build` compared only the total before it started. Now `capacity.free_space_floor()` gives one floor: 300 GB, or 15% of the disk if that is less, or
`FREE_SPACE_FLOOR_GB`. `build` checks before each load and stops the step with the room it needs; a rerun continues. `IngestionRun` refuses to start below 20 GB (2% of a small disk).
Small refreshes keep their own low reserve on purpose, so that daily votes still arrive when the floor is reached. The older plan-based Census loaders keep the 100 GB of their
contracts. Loaders that relied on the old default of 100 GB (the Census archive, the older Census downloads, the older FEC staging and
`govplan`) now follow the floor. A database on another disk than `DATA_ROOT` is not checked.

**The server froze at 09:20 UTC and waiting loads now survive a restart (2026-12-25).**
- The server stopped without a shutdown and was back at 09:26. The live database recovered by itself in seconds and nothing was being written. The server froze and its hardware
  watchdog reset it (`ipmitool chassis restart_cause`). Why it froze is unknown: no kernel message, no event log entry, load 7 and 80 GB of memory available ten minutes earlier. The stop of 2026-12-24 was a hardware watchdog reset after memory pressure.
- Lost: the restore test after five and a half hours, with no result. It runs with crash protection off, so its copy cannot be continued. It repeats on the next backup.
  Until it passes, `stage.acs_pums_record` and `fact.acs_bulk_estimate` stay. Also lost: the trial load of the 2008 one-year areas (its comparison with the files had passed).
- The loads that were waiting had stored nothing and wait again, now in lists run by `od-queue@disk`, `@web` and `@bls` (`docs/NIGHT-WORK.md`). One disk-heavy step runs at a time.

**One-year Census area tables of 2007 and 2008 (2026-12-25).** `load-area-tables --window 1` now goes back to 2007 (not loaded yet; no migration). These years come as one archive and one place list per state, 106 files, and the
table list is a workbook. The load is tied to one small list of those files with their checksums, so a changed file loads the release again. Decisions: the printed standard errors are not stored, because they are the margin of
error divided by 1.645; 32 undescribed columns of 2007 are skipped, because they repeat three tables that the list gives elsewhere (2,579 places compared, none different); any other undescribed column stops the load. One
correction to the published file: Puerto Rico's three population coverage rates of 2007 stand one column early and are moved. That is inferred from the values (the total has to lie between male and female) and from 2008, not stated by
the Census Bureau. 2005 and 2006 stay out: the Census website refuses 2006 and most of 2005.

**Five-year Census area tables of 2009-2020 (2026-12-25).** The reader for the older one-year releases now takes the five-year ones too (not loaded yet; the approval and its conditions are in the entry below). Each release
has two archives, tracts and block groups apart from all other places; `fact.acs_area_table.second_artifact_id` (migration `c9d1f4a7e325`) records the second. The publisher packed them in five ways;
`files.Package` opens all of them as one set of files, in place where possible. Only a tar.gz (2011-2016, and 2010's first archive) is packed again into the working folder, about 12 GB until the load ends. Python's tar
reader takes a tar.gz that was cut short for a complete one, so the helper reads the gzip layer to its checksum itself.

**One-year Census area tables of 2009-2019 (2026-12-25).** The same command reads the older format (`acs_sequences.py`, migration `b7c4e9d2a618`): about 180 files of numbers per state and year, and a separate
list that says which columns belong to which table. Decisions: a table left empty for a place gets no row and a `.` becomes NULL (in the files read the two never meet in one row, and the loader insists); place codes
get today's spelling so that years join, with the printed one beside it; eighty tables are listed twice in 2009 and 2010: in 2009 the second copy holds Puerto Rico's rows, in 2010 it repeats the first (503,681 rows compared, none different), so both years give one table each. The table list agrees with the
publisher's own templates for all sequences of the eleven years. The five-year releases 2009-2020 use the same layout in other packages, and would need roughly 300 GB. The operator approved them on 2026-12-25, once space allows: after the old survey tables are gone, one release first to measure it, always with 300 GB left free.

**One-year Census area tables (2026-12-25).** `load-area-tables --window 1 --year N` loads the one-year survey figures of 2021-2025 beside the five-year ones, in the same tables; no migration. Every
retained file of 2021-2024 was read first. The publisher describes six Puerto Rico tables of 2021 without giving them a file; the loader names them and still stops for any other gap. The checks
`area-tables-complete` and `area-tables-add-up` now know both lengths and every release: before, the first one would have failed after the queued loads of 2021, 2023 and 2024. Not on the live database
yet. Next: a reader for 2005-2019 and the five-year releases 2009-2020, which use other files.

**The Census Bureau's economic indicators have a loader (2026-12-25).** `load-statistics economic_indicators --year 2026` (migration `a3d8e5b2c917`): 21 programs, 2,614,901 values since 1956 (retail sales, trade,
housing starts, construction, factory orders, state taxes, new businesses), some by state. Fourth step of taking national series from their publishers. All 21 files were read in full and the published totals
agree with their regions; the trial load on the test server waits for disk space, and nothing is live yet. The publisher left test numbers for 2014 in the old mobile-home file: kept in the table, out of the view.
Checks: `economic-indicators-complete`, `economic-indicators-add-up`. Also fixed: `statistics-match-files` did not count the Federal Reserve tables and the jobs-and-wages tables, so its first run (it has never run live) would have reported good files as failures; a test now
compares its list with the loader's tables.
- `research-db series "retail sales"` finds them too: 13,960 series, ids like `census:MARTS:SM.44X72.US.SA`, millions and thousands written out in full. Timed on all 21 real files on the test server: 0.3 to 0.5 seconds.
  The publisher's error measures (`E_...`) are in `fact.economic_indicator` and not in the search.
Corrected 2026-12-26: Census sends these ZIP files labelled `application/octet-stream`, which the downloader refused. A ZIP with that general label is now accepted when its content is a ZIP archive, and refused otherwise. Trial with the real files the same day: 21 files in 4 minutes, all 2,614,901 values equal to the files, 355 MB, both checks passed.

**A data check now says when it had nothing to check (2026-12-25).** On an almost empty test database `check-data` reported "36 of 36 checks passed" (found by the fresh-setup test). Every check in
`inventory/checks.yaml` now names the data it `needs`; without rows there the result is `not_loaded` (migration `f1b9d3e7a268`), counted apart and raising no alarm. A check asked for with `--only` then exits 2, so a
queued job cannot take an empty table for proof. On the live database nine checks had nothing to check: amendment votes, the national accounts (2), the Federal Reserve (2) and the new census tables (4). A loader run before `init-db` now says so in one line. Two registry rows of `census.acs_5_bulk` (2022 B06008, 2024 B18121) were firewall pages marked as
downloaded; they are now `failed`. Nothing was lost: the first is in the kept archive, the second was never published.

**Census completeness list (2026-12-25).** The Census Bureau's own folder listings for the ACS and the 2000, 2010 and 2020 censuses were compared with what we hold:
[the list, with an order of work](research/2026-12-25-census-completeness.md). Never fetched: 2000 Summary Files 2-4, 2010 Summary File 2, all 3-year ACS releases, the 2020 redistricting file, the 2025 1-year ACS.

**The Treasury's Fiscal Data has a loader (2026-12-25).** `load-treasury` (migration `e4a7c2d9b516`, schema `treasury`, [ADR 0014](adr/0014-treasury-tables-as-published.md)): one typed table for each of the
186 published tables, with the Treasury's meanings as comments and in two lists. Third step of taking national series from their publishers. Tried on the test server with 17 tables, the awkward ones included: every
stored row equals its file. Full trial on the test server, 2026-12-26: all 186 tables, 19,248,638 rows, 3.7 GB, about two hours, both checks passed. For four small tables of certified
interest rates the Treasury states 14 more rows than it serves; `treasury.table_file` keeps both counts and the check fails on any other shortfall. The live load is still to run. Checks: `treasury-complete`, `treasury-debt-adds-up`. Guide:
[treasury.fiscal_data](datasets/treasury.fiscal_data.md).

**Federal Reserve Board releases have a loader (2026-12-25).** `load-statistics federal_reserve --year 2026` (migration `d2f6b8c1e945`): 18 releases, 15.0 million values since 1919 (2 GB), each series with the
publisher's words for its codes. A refresh replaces only the releases that changed. Second step of taking national series from their publishers. Tried in full on the test server (18 minutes): every stored value was read back and equals the files, and four series equal the copies we hold from FRED on all 23,645 days both have. Not on the live
database yet. The Board closes its download program in
2027: fourteen releases have lasting files, DSR (household debt service) still needs one. Checks: `federal-reserve-complete`, `federal-reserve-adds-up`.

**Dagster chosen, first stage built (2026-12-25).** ADR 0013: Dagster (free, self-hosted) becomes the scheduler, OpenTelemetry goes under `spans.py`, dbt stays, `dlt` only for new paged feeds.
Stage 1 (`orchestration.py`, `docs/orchestration.md`) shows the 79 steps of `inventory/build.yaml` and copies finished commands from `ingest.command_run`. It cannot start a load. Next is stage 2: alerts that arrive.

**One backup copy here, one on Drive (2026-12-25).** The operator ended the second dump copy on the system disk. [Storage and backup](storage-and-backup-plan.md) is rewritten to match how it works now; the
September plan is archived.

**Unemployment for every state, county, city and metro area (2026-12-25).** `load-unemployment` (migration `c8e3a5f1d704`, `ingestion/local_unemployment.py`) reads the Local Area Unemployment Statistics from
BLS's data service: states from 1976, the others from 1990. The site's list of areas refuses programs, so it asks about every area of `core.geography` and records which ones BLS does not publish. A key
allows 500 requests a day; the load stops there with exit code 2 and goes on the next day. Checks: `unemployment-covers-every-county`, `unemployment-adds-up`. Not on the live database yet.

**Connecticut's old and new areas are linked (2026-12-25).** `load-district-crosswalk` now also loads `connecticut_regions.py`: 19 county, 886 tract and 2,719 block group links, 2020 to 2022, from the
Census file `acs22_cousub22_blkgrp20_st09.txt`. Check: `connecticut-linked`. Not on the live database yet: run the command once after the merge.

**Heavy work waits for a calm machine (2026-12-25).** `calm.py` and `research-db server-calm [--wait]` replace the private rules of `meta/quiet.sh`; `build` asks before each load. Agreed with the session
that brings in Dagster: this check only says whether to start now, while order and parallel limits belong to the scheduler.

**New Census areas are added to the place list (2026-12-25).** `load-area-tables` adds every state, county, county subdivision, tract, block group, place and ZIP area of its release to `core.geography`
(`repositories/census_places.py`); before, 4,115 areas of 2022 had no row and joins skipped them. Voting districts still come only from the map files. Check: `area-places-linked`.
Not yet run on the live database: after the merge, run `load-area-tables --year 2022` once (it loads no values again).

**North star and turns (2026-12-25).** `docs/north-star.md` records the operator's long-term direction, the least-effort rule and the measured distance to it. Waiting loads on this server now take turns, two at a time
(`meta/quiet.sh`), so that they do not all start when a backup ends. The BLS key may be called `BLS_API_KEY` or `BLS_TOKEN`; one request with it succeeded.

**National accounts from their publisher (2026-12-25).** `load-statistics national_accounts` loads BEA's complete text files of the national accounts and fixed assets: 17,364 series, 4.1 million values, 1901-2026
(migration `b6d1f8a3c927`; view `fact.national_account`). First step of replacing FRED copies: GDP, real GDP, PCE and core PCE prices equal the FRED rows except in July-October 2026, which BEA revised in December.
Proved on a trial database; not yet loaded live.

**One documentation index (2026-12-25).** `docs/README.md` lists every current document; finished handoffs, audits and superseded plans are in `docs/archive/` with their links repaired. Older entries
below name those files at their former place in `docs/`. `tests/test_documentation.py` checks links, the index and command names.

**Monthly state legislature copy (2026-12-25).** `refresh-openstates` could never download: it called a command that does not exist, and the timer skipped the step. Now `restore-openstates`
restores a month into its own database and compares it with the active copy, and `activate-openstates` swaps the names; the previous copy is kept. Promoted rows name the file the active copy came from
instead of a fixed `data-2026-07`. A test checks that each step of the job names a real command. Not yet run on live data. Where things are recorded: decisions and open questions in
`docs/NIGHT-WORK.md`, dated changes here, code history in the pull requests.

**Complete 2000, 2010 and 2020 censuses (2026-12-24).** `load-decennial --year` 2020, 2010 and 2000 (migrations `e2b7f4a9c156`, `f8d2a6b3e071`, `a4c9e1f7b382`) load every table for every area down to the
block: 249 tables of the 2020 Demographic and Housing Characteristics file (14.2 GB) and 333 of 2010 Summary File 1, whose Urban/Rural Update replaces the files of 2011, and 286 of 2000 Summary File 1. Every figure is compared
with the files before a table is kept. The 53 area lists of 2020 were read together: 11,263,667 areas, and states, counties, tracts, block groups and blocks each add up to 331,449,281 people.
The lists of 2010 and 2000 have no GEOID; ours were compared with Census's API. The older `fact.decennial_dhc_value` and the 11,379 rows for parts of areas in `core.geography` that only it uses can go once
the new tables are live. Tests read the newest schema version from the migrations instead of a constant.

**Every New York City bill (2026-12-24).** `load-local-nyc` now loads all bills since 1998 (11,622) instead of the newest 200, checked against the city's own count. Guides were added for these, for
presidents and for the 2020 census, which is nearly empty: two numbers per state and county, and most of its rows are parts of an area (urban, rural) typed as whole ones in `core.geography`.
The plan for the full censuses is in `inventory/charters/census.decennial.yaml`.

**One view of a county (2026-12-24).** `mart.mart_county_year` joins ten national tables into one row per county and year since 1969: income, population, poverty, insurance, jobs, homes,
house prices, tax returns and moves. It is a view, so it follows the tables. Checked on real data: 2013 adds up to 989,979 homes permitted, and people moving in equal people moving out within 0.01%.

**Survey of election offices (2026-12-24).** `load-statistics election_survey` loads the Election Assistance Commission's survey of 2008-2024 (migration `d4e8b1a6c793`): registration, mail and
provisional ballots, polling places and turnout of about 6,500 offices a year, near 20 million answers. The newest corrected file of each year is used. Answers per question equal the code books of
2018-2024 except where a state corrected later. In 2012 one section prints the names of 736 towns a line off; the codes are right. Wisconsin has
no county code from 2016 on, and about 40 codes no code book explains are kept as printed.

**Finances of each government since 1967 (2026-12-24).** `load-statistics government_finances_history --year 2012` loads Census's historical archive (migration `c7a2e9f4b581`): 1,702,111 yearly
records of governments, 1967 and 1970-2012, with 529 figures each, in three tables like the three published files, plus the archive's list of governments and of changed numbers. It fills 1993, 1994
and 2007-2011, which the yearly files lack. It is a restated version, so it is kept apart from `fact.government_finance_item`; no join between the two numbering schemes has been tested.
The same command loads the school finances of 1987-1991 into `fact.school_finance_early` (81,356 systems and colleges, as many as the guides count). In 1991 four taxes and charges are printed
in other places than the guide says; they are stored under what they are.

**School finances (2026-12-24).** `load-statistics school_finances` loads Census's survey of every public school system, fiscal years 1992-2024 (migration `b6f1d4c8a392`): up to 172 figures a system and
the flags of figures the state did not simply report. `nces_id` joins them to district boundaries and child poverty. Census's own text file of 2022 is cut off after 1,729 of 14,105 systems; the
workbook is used. Federal and state revenue equal the published national totals of 2002-2024, except 2007, 2019 and 2021, where Census's files differ from its own report by 0.1% or less.

**Nominations and treaties (2026-12-24).** `sync-executive-business nomination|treaty --congress N` loads them from Congress.gov (migration `a9c5e2d7f431`, ten `core` tables):
nominations since 1981 with every nominee, action, committee and hearing, and treaties since 1949. `mart_senate_executive_votes` joins about 3,450 Senate votes to them by
number. `sync-executive-business amendment` adds the amendments of 1981-2002, which were missing, with the roll calls they name. Nominees stay names as printed. The whole history needs about 225,000 requests, 12 hours at the pace Congress.gov answers.

**Federal election results (2026-12-24).** `load-statistics election_results` loads the FEC's official workbooks of 2002-2024 (migration `f5c8e3b1d694`): every candidate, party line, total and
note, and each round of voting. Candidates add up to the printed totals, except Texas 2020 (460 votes, as published). Nothing is joined to members: that gate stays closed.

**Restore test of the December 23 backup (2026-12-24).** The backup restored without an unexpected error, but the test reported fewer bills, actions, artifacts and runs than the backup's
list. The list was counted after the three-hour dump while loaders kept writing: the restored 4,931 runs are exactly those that existed when the dump began. The backup script now
takes the counts and the dump from one frozen view, and the test server skips crash safety to restore faster. `stage.acs_pums_record` stays until a test passes with the new script.

**Income on tax returns by county (2026-12-24).** `load-statistics county_income` loads the IRS county data of tax years 1989-2023 (migration `e4b7d2a9c581`): six figures a county
through 2009, up to 163 by class of income since. Meanings come from each year's guide and are column comments. A file whose columns differ from the list for its year is refused.

**Moves between counties (2026-12-24).** `load-statistics county_migration` loads the IRS county-to-county flows 1991-2024 in both directions (migration `d1a6c3f8b249`).
All 34 years were loaded on a trial database with every value equal; 1997 first failed, because Alabama's file starts with the national totals. Inflow and outflow files agree on returns and people except in 95 pairs
of 2015. A few printed state codes of 1994 and 2002 are misprints and are replaced by the state the file covers.

**Jobs and wages, more FRED series, daily checks (2026-12-24).** `load-statistics jobs_and_wages` loads the BLS census of jobs and wages 1990-2025 for every area and industry
(migration `c9f4a1e7b538`, compressed, in bulk through DuckDB). 78 national FRED series were added. `check-data` runs in the daily monitor and, with the slow checks, every Sunday
(`od-check-data.timer`). A bill whose GovInfo record lacks its number is now read from its package name, which stopped the 108th Congress.

**Voting survey in tables (2026-12-24).** `load-statistics voting_survey` loads every person record 2010-2024 with every column (migration `b3e8f6d1a472`). The columns come from the
publisher's layouts in `inventory/cps_voting_layout.csv`; weighted voters equal Census's published totals (check `voting-survey-turnout`).

**Why 18,012 lobbying filings were missing (2026-12-24).** Through 2006 thousands of filings share one posting time, and the Senate's pages overlap where the order has ties: 1999
returned 31,498 rows, but only 28,467 different filings. `load-senate-lda --full-year` now compares each posting day with the publisher's count and reads the short days again
in other orders until every filing is held. The Senate's date search reads a bare end date as the midnight that starts it, which hid the last 5 filings of 2008; the
search now names the end of the day.

**Government finances and county population by age (2026-12-24).** Two more `load-statistics` products (migrations `f4b1c8e6a927`, `a7d2e5b9c316`): `government_finances` 1992-2024 and
`county_population_by_age` 2000-2025. Traps are in `docs/datasets/national-statistics.md`: thousands of dollars, samples outside census years, government numbers that change in 2017,
and a layout document that gives the wrong ages for 2000-2010.

**National statistics loaded as typed tables (2026-12-24).** `research-db load-statistics PRODUCT --year N` loads poverty, health insurance, building permits, house prices and
regional accounts (migration `e2f7a9d4c813`), every value compared with its file. Guide: `docs/datasets/national-statistics.md`; all guides: `docs/datasets/README.md`.
Proofs compare the stored value with the value read, so they cannot see a column given the wrong meaning: read the publisher's layout for each year as well.
The overnight work list and its decisions are in `docs/NIGHT-WORK.md`.

**Individual donations in PostgreSQL (2026-12-24).** `load-fec-indiv` now loads `fact.fec_individual_item` instead of Parquet files (migration `c6d8f1a3e540`, ADR 0011).
Real 1980 and 2012 files loaded on a trial server with every value equal. The 2010 file has six lines in an older encoding, and the FEC has republished 2022 and 2024 since
our copies. The full load of all cycles waits for the operator.

**Area tables, compressed (2026-12-24).** `research-db load-area-tables --year N` loads every Census survey table for every published area of one release into `fact.acs_area_value`
(migration `a4e9c7b2d156`, ADR 0010), 10 tables at a time, each compared with the published files before it is saved. Nine real tables took 300 MB compressed instead of 1,951 MB.
The nightly backup leaves these rows out, and `restore_drill.sh` now restores compressed dumps; both scripts were run on a trial database. TimescaleDB 2.32.3 has been installed
on the live server since 07:07 UTC; the first load switches it on in `opendiscourse`. The order is 2022 first, then the operator sees its size and speed.

**Server hang and restart (2026-12-24).** Too much disk work at once hung the server at 06:22 and its hardware watchdog reset it. PostgreSQL recovered by itself; the backup of that
night did not finish. The interrupted jobs run again from the main folder, one heavy job at a time. All extra worktrees and the 17 leftover test containers are removed.

**Worktrees checked, TimescaleDB conversion tested (2026-12-24).** All eight extra worktrees held only work already in `main`; four idle ones are removed, four still run jobs.
TimescaleDB will not convert a table that is already split by year, so compressing those means copying each into a new table. Lobbying filings reach 1999 but fall 18,012 short
of the publisher's count (1999-2006 and 2008); not yet explained. Nothing has been dropped.

**American Housing Survey loaded; two checks corrected (2026-12-23).** All 41 survey years 1973-2023 are in `fact.ahs_record` (7,939,751 records in 144 files, 9.9 GB).
`housing-survey-matches-publisher` could not run because the planner asked every year for a column only recent years have; it now chooses its years first.
`survey-records-match-publisher` passed its 30-minute limit; a check can now list values in `each` and run once per value, here per year.

**Survey records complete; area tables measured (2026-12-23).** All 25 survey years 2000-2024 and the 1996-1998 test counties are in the live database with every value
equal to the files. The 2022 area release (1,182 tables) would take 225 GB in today's layout and 28 GB compressed, so compression comes first: numbers in
`docs/superpowers/specs/2026-12-23-census-overhaul-design.md`.

**Survey test counties, 1996-1998 (2026-12-23).** `research-db load-test-counties` loads all 16 published files into `fact.acs_test_county_housing` and
`fact.acs_test_county_person` (migration `d2b7f4c81e93`), apart from the national tables: other columns, seven county areas. Every line is rebuilt from the
database and compared before saving. The 1996 New York archive repeats Nebraska's 1997 files byte for byte; they are stored once, as 1997.
**Old survey table, first proof (2026-12-23).** 2023 homes: all 1,620,290 records of the state files and of the national file, plus Puerto Rico's 16,667, are
in the new table with equal values; so are its 3,405,809 people in the state and national files. Other years are still to be proved; nothing has been dropped.
**Survey year 2007 (2026-12-23).** Census prints the insurance cost 10000 (the dictionary's maximum) as `01E4` for 334 homes, which stopped the load. The loader
now writes such whole numbers out, in number columns only; codes stay as printed.

**American Housing Survey tables (2026-12-23).** `research-db load-housing-survey --year N` loads every record, 1973-2023, national and metropolitan, into
`fact.ahs_record` (migration `c5a9e2d7f418`), reads each one back and commits only if all match. One file has up to 2,290 columns and the names change
almost completely between redesigns, over PostgreSQL's limit of 1,600 per table, so codes and numbers sit in two typed lists and `fact.ahs_column` names each
position (ADR 0009). The 2017-2023 files add up to the publisher's own estimates. Guide: `docs/datasets/census.american_housing_survey.md`.
**Backup and restore test (2026-12-23).** The nightly backup leaves out the survey records, which a loader rebuilds. `restore_drill.sh` takes `DRILL_DIR`, because a
full restore is about 200 GB and Docker's disk has 122 GB free. ZIP members Python cannot unpack (Deflate64) are kept and reported as untested.

**Census download gaps closed (2026-12-23).** Government finance archives of 1992 and 1994-2000 are self-opening Windows files (`MZ` in front of a
normal ZIP); `files.py` now reads them. Census has no 2004 finance folder: the 2004 files are in the 2005 folder, already kept. `download-census` also
gains poverty and income for 1993, 1995, 1996 and 2025 (none published for 1994; the 1989 folder is empty; no school districts for 1996 and 1998; the 1996
"unrevised" PDFs are left out because Census replaced them), and `government_finances_history`: 25 files, about 4 GB, 1900-2012.
Also `american_housing_survey` 1973-1999 (about 370 MB; 2001-2023 were already kept): Census publishes a national or metropolitan sample, or both, every
year except 2000, 2006 and even years after that. A firewall page ("Request Rejected", sent as a normal answer) is now retried slowly, then named as the cause.

**Census survey records as typed tables (2026-12-23).** `research-db load-survey-records --year N` loads every person and home of one ACS survey year into
`fact.acs_pums_person` and `fact.acs_pums_housing` (315 and 283 published columns, one partition per year, migration `b3f8d1a6e247`), reads every value back and
compares it with the file, and commits only if all match. The publisher's own state totals are loaded beside them (`fact.acs_pums_control_comparison`).
**The design said 2020 had no one-year file; it does:** the Census Bureau published one with experimental weights. All 349,304 homes compared from the five-year
file are in it with the same answers, and it has five more columns, so 2020 uses it for the states and the 2016-2020 file only for Puerto Rico.
Guide: `docs/datasets/census.acs_housing_archive.md`. Not loaded yet: the 1996-1998 test counties and the housing survey. The old table stays until the three checks pass.

**Extra national datasets, price rule removed, one working folder (2026-12-23).** `research-db download-census` now also keeps poverty and income
(SAIPE), health insurance (SAHIE), building permits, county population by age and race, state and local government finances, the voting survey, BEA
regional income and output, and the FHFA house price index. Files only; no loaders yet. The ban on market-price data came from an AI review of
2026-09-14, not from the operator, who removed it. Work now happens in the main checkout; finished worktrees and branches were removed.

**Alert webhook delivery added (2026-12-20).**
- `research-db runs alert` can POST each changed batch as JSON to `ALERT_WEBHOOK_URL` (optional; `.env` or the
  environment). The body has `source` (`opendiscourse`), `event` (`command-center-alert`), `fired`, `resolved` and
  `alerts` (the same redacted records written to the alert file). Nothing is sent when no alert changed. The URL
  (which often holds a secret token) is never stored or logged; output reports only its host.
- Delivery is at-least-once: a failed POST (non-2xx, timeout, transport error) leaves the batch in
  `<file>.state.json` under `pending` and retries it on the next check, while the local alert file and active set
  are still updated. `runs alert` exits nonzero while delivery is failing. Requests time out after 10 seconds; the
  pending queue keeps the newest 500 changes and reports any dropped older ones.
- Tests: `tests/test_alerts.py` covers payload/host-only reporting, no POST when nothing changed, resolved
  delivery, failure queue and retry, transport-error reporting without the URL, and the queue cap. Live smoke
  with a local HTTP receiver: first run POSTed 8 fired records, second run sent nothing.
- **Open:** email delivery (optional later). No webhook is configured on this host yet.

**Census survey records were loaded twice, and seven years were missing (2026-12-23).** `stage.acs_pums_record` holds every 1-year PUMS
record twice: Census publishes a national file and one file per state with the same rows (2005 and 2023 housing counts match exactly). No
mart or report reads the table. Discovery now takes only the national and Puerto Rico files. It also gains 2000-2004 (listed by mistake as
"not published"), 2007 and 2008 (they sit in a `1-Year/` folder), and the official data dictionaries. In 2000-2002 the `PUMA` column holds a state code.
The 5-year files are downloaded but not loaded. Next: typed `fact.acs_pums_person` and `fact.acs_pums_housing` beside the old table.
`files.py` is the shared way to open ZIP, gzip, CSV and fixed-width files; new loaders use it.

**Voteview is not a replacement for official votes (2026-12-23).** Congresses 102-119: Senate counts are equal in all of them, and the House
Clerk has the same or more votes than Voteview (it leaves out some quorum calls). Clerk files start in 1990 and Senate files in 1989, so
earlier votes and the ideology scores come from Voteview.

**PostgreSQL only, with compression (2026-12-23).** The operator settled on one PostgreSQL database plus TimescaleDB compression.
Samples of the raw Census survey, FEC and business tables shrank 9 to 27 times with every value unchanged. Nothing is built or changed
live yet; the operator approved the design (`docs/superpowers/specs/2026-12-23-postgres-only-storage-design.md`) the same day. This replaces the note below
about moving PUMS to Parquet. `AGENTS.md` now has rules for AI sessions working side by side.
The Parquet store for FEC individual donations (Phase 10C below) was merged under the older plan and has to move to a typed PostgreSQL table.

**Phase 10 — Instant Bill Citations, State-Level OpenStates Dossiers & Cold-Tier FEC Individual Contributions (2026-12-23, PRs #277, #279, and Phase 10C):**
- **Materialized bill citations & Explorer hardening (PR #277):** Converted `mart.mart_bill_clause_citations` to a materialized indexed table (`post_hook` indexes compatible with `dbt-fusion` and `dbt-core`; **1,992,715** extracted U.S.C., Public Law, and dollar citations live on port `5434`), dropping `get_bill_dossier(119, hr, 1)` from ~14.2 s to **223.6 ms** warm. Replaced slow `count(*)` on 11.4M-row `core.document` in `/api/stats` with `pg_stats` (**36.5 ms**), added HTTP `504` handling for read-only statement timeouts, and polished frontend URL routing (`/bills/...`) and keyboard shortcuts.
- **State-level OpenStates dossiers in Explorer & MCP (PR #279):** Extended `queries.py`, `api.py` (slash-safe `{external_id:path}` routing for `openstates:ocd-person/...`), `mcp_server.py` (`get_state_bill_dossier`), and `web/src/` (`StateBillDossier.tsx` + state voting profiles and executive terms in `PersonDossier.tsx`). Live-verified on port `5434` (`SD HB 1174` with governor actions, `openstates:ocd-person/5e54c6e7-...` with 6 state sessions).
- **Cold-tier FEC `indiv` Parquet + DuckDB connector & dossier integration (Phase 10C):** Shipped `FecIndivParquetConnector` (`uv run research-db load-fec-indiv --cycle YYYY [--all-cycles]`), `mart.mart_member_fec_committees` (**6,277** rows linking **1,534** members to **4,002** official FEC committees, 6/6 dbt tests), read-only DuckDB reader (`src/opendiscourse_research/web/cold_fec.py`), `GET /api/person/{ns}/{id}/individual-donors`, MCP tool `get_person_individual_donors`, and the **Individual Donors (Cold Tier)** tab in `PersonDossier.tsx` (always carrying the mandatory `52 U.S.C. 30111(a)(4)` notice and excluding `memo_cd = 'X'` from sums). Loaded live 2026 FEC `indiv` cycle (**40,197,218** rows, exact line-count match, **1.3 GB** across 161 Zstd Parquet parts; live DuckDB query for `bioguide:P000197` returned **23,510** itemized contributions totaling **\$4,037,513** in **2.4 s**). Updated `inventory/charters/fec.individual_contributions.yaml` (`status: active`) and `docs/EXPLORER-QUICKSTART.md`. Disk headroom: **919 GB free** on `/home/cbwinslow/workspace` (300 GB floor).

**Data checks (2026-12-23).** `inventory/checks.yaml` + `research-db check-data [--only X] [--slow]`, results in `ingest.data_check`, failures shown by
`runs anomalies` / `runs alert`. First run found four Senate votes of 2000 and two House votes of 2026 missing. Source files are being copied to the
operator's Google Drive (`backups/opendiscourse`). Storage measured: `stage.acs_pums_record` is 286 GB as JSONB (key names repeated in every row, rows just
under the 2 KB size at which PostgreSQL starts compressing); one real file is 111 bytes per row as Parquet, about 16 GB for the table. Moving it needs an
operator decision, because ADR 0007 says PostgreSQL only.

**Jobs by district: Connecticut, Illinois and New Hampshire (2026-12-22).** The full LODES load finished with 1,079 state-years and refused
every year of CT, IL and NH, because the crosswalk marks a few blocks (81, 72 and 3, mostly open water) as district `9999`. Those blocks are now
left out and the jobs in them are reported as `jobs_in_no_district` (0 for CT and NH in 2022); above 0.5 percent of jobs the load stops.

**House stock trades, and better tracking (2026-12-22).**
- Operator approved linking House trade reports to members by seat and filing date. Measured on all 7,986 listed reports
  first: seat and date alone would have tied about 60 to the wrong person (former members reporting late, usually to their
  successor). So the rule also needs one holder over the 45 days before filing, and a last name can block a link but never make one.
- `fact.house_trade_report` and `fact.house_trade` (`load-house-trades --year N`, `link-house-trades`), `mart.mart_member_trades`,
  a section in `member-report`. `pdfplumber` reads all 354 trades in 27 sample reports; `pypdf` missed 26. Scanned forms are marked, not guessed.
- Awards: FY2020 and FY2021 assistance ran out of memory (4 GB limit) in the summing step, so awards are now summed in batches.
  Loaded years 2012-2025 are within 0.8 percent of USAspending's own yearly totals for both families; FY2026 contracts are 5.7 percent under a newer publisher snapshot.
- `ingest.command_run.code_version`; failed commands that print a message now also store the reason; every connector stage is
  timed in `ingest.span`; `spans.traced` decorator; `BaseConnector` for new sources.

**Column check, older laws, slow bulk loads (2026-12-22).**
- `research-db check-columns` compares each publisher's newest kept file with the one before and exits 2 on added or removed columns. First run:
  IRS income 2023 replaced `a07260`/`n07260` with `07262` and `07265`; ACS 2024 added columns to B02015 and B02018; housing survey 2023 changed many.
- 13 ACS 2021-2024 tables were kept as "Request Rejected" web pages (from before the downloader refused HTML). 11 are refetched; 2022 B06008 is
  still refused and 2024 B18121 is not published (404). None is among the 65 loaded topics.
- Bills before 2003 had no laws because the Congress.gov loader ignored the `laws` field. `link-bill-laws` filled 5,851 bills (97th-107th) from kept
  records. Rerun it when the 93rd-96th finish loading.
- COPY loads now wait for the server (`sql_trace.PacedCopyWriter`). Without that the driver queued 2.4 GB and the 2026 awards write slowed to
  about 1,000 rows a second; it now takes 35 MB a second.

**Member report (2026-12-22).** `research-db member-report P000197 [--congress N] [--json] [--output FILE]` puts one member's votes, bills,
committees, campaign money, outside spending, lobbying on sponsored bills and district figures on one page, by BioGuide id. It reads only.
It leaves out House disclosures (no member id) and past committees (not loaded), and says so. `mart_lobbying_bill_links` is now a table with an
index on `bill_id` (79 s as a view), so rebuild it after lobbying loads. `mart_member_pac_transfers` has an index on person and cycle.

**House member votes for 1990-2002, lost votes and older bill links (2026-12-22).**
- 7,327 House roll calls before 2003 had no member votes: the Clerk published last names only. `load-early-house-votes` takes them
  from Voteview by ICPSR number and compares every roll call with the Clerk's totals.
  Known gap: Voteview has no 1990 votes for Patsy Mink (M000797); about 124 roll calls from September 1990 are one vote short.
- 239 House (2000) and 154 Senate votes (1989, 1995, 1996) were lost to a network failure on 2026-12-20 and are loaded.
- `link-vote-bills` now covers the 101st Congress on; its default used to start at the 108th.

**Federal awards keep every published field (2026-12-22, operator request).**
- The first loader kept 19 of 297 contract columns. `award_fields.py` now places all 297 contract and 116 assistance columns:
  with the award, once per recipient and year (`fact.federal_award_recipient_year`), or as a code name (`fact.federal_award_code`).
  Skipped with a reason: phone, fax, DUNS and values built from others. PostgreSQL only, as ADR 0007's amendment decides.
- View `mart_federal_contract_awards` puts bids, pricing, set-asides and values in words. The original district code is kept too.

**All ACS 5-year releases live, 2009-2024 (2026-12-22).**
- 65 tables for the nation, states, counties and congressional districts. State and district populations add up to the nation in all 16 years.
- `mart_district_metric_history` holds the 12 curated district metrics for every release, each on its own boundary;
  `mart_district_metric_value` is now its 2024 slice (5,328 values unchanged). Unemployment starts with 2011, education with 2012.
- No boundary is linked for Puerto Rico before 2024 or for DC before 2016.

**A clean copy rebuilds the core; partial mart rebuilds fixed (2026-12-22).**
- From an empty database: members, committees, maps, Voteview, rates, award totals, and bills and votes of the 119th Congress
  loaded, and all 37 marts built with 197 of 197 checks. Not tried from empty: the other steps in `inventory/build.yaml`.
- Rebuilding one mart dropped the views on top of it; four were missing live and are restored. `build-marts --select` now
  rebuilds everything downstream too.

**Federal court case index (2026-12-22).**
- `load-court-cases --year` loads GovInfo's USCOURTS listing into `core.document` (`federal_court_case`); view
  `mart_federal_court_cases`. Appeals, district, bankruptcy and special courts. Supreme Court cases are not in it, and opinion
  text is not loaded.

**Every federal award since fiscal 2007 (2026-12-22).**
- `load-federal-awards --fiscal-year` reads USAspending's complete yearly files into `fact.federal_award_year`: one row per
  award and year, recipients linked by UEI only. The publisher's yearly files do not go back before 2007.
- `mart_federal_awards_by_district` (v2) is now a view over that table; it replaces the 200-award sample in `core.document`.

**Correction: 2009 business patterns were stored as 2010 (2026-12-22).**
- On 2026-08-07 a load of 2010 also picked up the staged 2009 state and county files (that scoping bug was fixed since) and
  stamped them 2010, so 2010 state and county sums were double and 2009 had only the nation. Relabelled by source file;
  the retained files were right. A reload now also corrects the year. Found by comparing state, county and nation totals.

**Census survey tables for every release since 2009 (2026-12-22).**
- `load-acs --year` loads the 65 tables in `inventory/acs_core_tables.yaml` for the nation, states, counties and districts
  into `fact.acs_table_row`. Districts use the map of the Congress named in each row. Needs migration `f7a3d1c8e264`.

**One command rebuilds the database (2026-12-22).**
- `research-db build [--profile core|standard|full] [--only X] [--list]` runs `inventory/build.yaml` in order. The command
  ledger (`ingest.command_run`) is its memory: finished commands are skipped, the newest period is refreshed when old.
- New one-step commands: `load-boundaries`, `load-population`, `load-district-crosswalk`, `build-marts`.
- `init-db` now creates Congress, House, Senate and the presidency from their published ids. Until now they came only from
  an OpenStates dump, so no member, bill link or vote could load on a new machine.
- Checked from a clean clone against an empty container database. Not covered yet: ACS, OpenStates, DHC (listed in the manifest).
- A new source is finished only when it has a step in `inventory/build.yaml`.

**Phase 9 — Dark Investigative Newsroom Explorer, Read-Only API & MCP Server, Search Indexes & 24-Cycle PAC Coverage (2026-12-22, PRs #256, #257, and Phase 9C):**
- **PostgreSQL 17 search extensions & indexes (PR #256):** Accepted `docs/adr/0008-search-extensions-and-explorer-architecture.md` (portable contrib `pg_trgm`, `unaccent`, `btree_gin`, `btree_gist`, `pg_stat_statements` vs. optional `pg_duckdb`, `pg_search`, `pgvector`, Apache AGE). Applied Alembic revision `e4b7c2d9a153` live on port `5434`; live search latency verified under 150 ms (`search_person` 5.6 ms, `search_org` 9.9 ms, `search_bill` 22.4 ms, `stats` 39.7 ms, `search_clauses` 126.1 ms).
- **Read-only FastAPI backend & Warehouse MCP server (PR #256):** Shipped `uv run research-db serve` (`src/opendiscourse_research/web/api.py`, session-level `default_transaction_read_only=on`, optional provider-neutral `POST /api/brief` over any OpenAI-compatible endpoint) and `uv run research-db mcp-serve` (`src/opendiscourse_research/web/mcp_server.py`, zero-dependency stdio JSON-RPC 2.0 exposing 6 allowlisted read-only tools).
- **Dark Investigative Newsroom Frontend (PR #257):** Shipped React 19 + TypeScript + Vite + Tailwind CSS v4 app (`web/`), pre-compiled into `src/opendiscourse_research/web/static/` (zero Node.js needed for citizens) with dark/light toggle, `/` search bar, live coverage strip, Politician / Organization / Bill Dossiers, separated PAC direct vs. outside FOR/AGAINST KPIs, printable report stylesheet, JSON/CSV downloads, and optional Cited AI Brief panel.
- **Full 24-cycle FEC `pas2` (1980–2026) & multi-year USAspending/LDA coverage:** Loaded remaining 10 historical FEC `pas2` cycles (`1980`–`1998`, **2,061,135** rows) and rebuilt `mart.mart_member_pac_transfers` (**2,231,668** rows, **1,533** members, **18,245** PACs, **24 cycles 1980–2026**: **\$6.32B** direct contributions `24K`/`24Z`, **\$2.61B** outside spending supporting `24E`, **\$6.82B** outside spending opposing `24A`; 14/14 dbt tests). Expanded USAspending across FY 2020–2026 (`mart.mart_federal_awards_by_district`: **2,467** awards, **621** UEI orgs) and rebuilt `mart.mart_organization_overview` (**952,604** canonical orgs, **5,933,332** linked evidence records; 12/12 dbt tests). Confirmed `od-lda-backfill.service` is actively streaming full-year 1999–2026 Senate LDA filings (`mart.mart_lobbying_filings`: **36,000+** filings and climbing). Recorded operator-approved cold-tier Parquet/DuckDB charter `inventory/charters/fec.individual_contributions.yaml` and plain-English citizen guide `docs/EXPLORER-QUICKSTART.md`. Disk headroom: **1.2 TB free** on `/home/cbwinslow/workspace`, **134 GB free** on `/`.

**Jobs and district business history (2026-12-22).**
- `load-lodes --all` loads every state for 2002-2024 on today's districts (user unit `od-lodes-backfill`, resumable).
- `load-cbp-districts` covers 2018-2023, each year on the Congress its workbook names; 2018-2022 are loaded.
- The checkout guide now installs the `ingest` and `spatial` extras: a plain `uv sync` lacked the Excel and shapefile
  readers, so those loaders failed on a new machine.

**Bill text before 2013 (2026-12-22).**
- `backfill-govinfo-collection --collection BILLS` loads bill text for 1993-2012 (103rd-112th Congress) as
  `govinfo_bill_html` documents, linked to `core.bill` by Congress, type and number, and searchable in
  `mart_bill_clauses`. About 180,000 documents at a polite pace; runs as the user unit `od-billtext-backfill`.

**Correction: withheld business-pattern figures were stored as zero (2026-12-22).**
- The Census Bureau prints 0 where it withholds a County Business Patterns figure (flag D or S; before 2007 `empflag`).
  `load_cbp` copied the 0, so in 2010-2016 about two thirds of `fact.business_pattern` rows claimed no employees.
  Do not use sums or zeros taken from 2009-2017 rows before this date. The loader now stores NULL and keeps the flag.
- Existing rows are repaired in place from their stored flags; the raw staged rows and files are unchanged.
- New `load-business-patterns --year Y` (1998-2023) sizes, downloads, stages and loads one year and resumes.

**Option 3 & Option 1 multi-year accountability expansion completed (2026-12-22, PRs #248, #251):**
- **Option 3 (approvals & automation):** Operator approved FEC `pas2` (`inventory/sources.yaml` + `inventory/contracts/fecbulk.yaml`,
  `enabled: true`, `approval: approved`, cycles 1980–2026). Fixed `scripts/ops/od-refresh-openstates.service` to call
  `%h/.local/bin/uv`, installed and enabled `~/.config/systemd/user/od-refresh-openstates.timer` (monthly 5th 06:00 UTC,
  next run 2027-01-05 06:10 UTC).
- **IRS Form 990 full publisher history (2017–2026):** Verified live via HTTP HEAD that `apps.irs.gov` TEOS CSV indexes
  begin in 2017 (2015–2016 return HTTP 404; 339.9 MB total for all 10 years). Loaded all 10 years (2017–2026) via COPY;
  `mart.mart_nonprofit_organizations` now holds **916,393** EIN-keyed nonprofit/NGO organizations and **5,864,872** filings.
- **USAspending & Senate LDA scaled (PR #251):** Added page pagination (`<=100/page`) to `UsaspendingClient` and polite
  429/5xx retry to `SenateLdaClient`. Loaded FY 2023–2025 USAspending awards (`mart.mart_federal_awards_by_district`:
  **1,437** awards, **467** UEI organizations) and 2024–2025 Senate LDA filings (`mart.mart_lobbying_filings`: **2,000**
  filings, **734** registrants, **1,948** clients).
- **Unified organization spine rebuilt & tested:** `mart.mart_organization_overview` now unites **922,723** canonical
  organizations (**916,393** EIN, **3,181** OCD, **1,948** LDA clients, **734** LDA registrants, **467** UEI) with
  **5,870,305** linked evidence records (35/35 dbt tests passing across all 5 accountability marts). Disk headroom:
  **1.2 TB free** on `/home/cbwinslow/workspace`, **138 GB free** on `/`.

**Lobbying: full-year, resumable load (2026-12-22).**
- `load-senate-lda --year Y --full-year` loads every filing of a year in blocks of 1,000 (own file, own transaction),
  skips finished blocks on a rerun and compares the count held with the publisher's count (exit 2 when short).
- `LDA_API_KEY` is optional and raises the request rate. The 1999-2026 history runs on the server as the user unit
  `od-lda-backfill`; check it with `systemctl --user status od-lda-backfill`.

**Context data widened toward 2000 (2026-12-22, operator: every dataset back to 2000 where the publisher allows).**
- BLS: held only 2007-2016, because without a key the API answers just the first ten years of a longer request and still
  reports success. `ingest_batch` now asks in windows from 2000 and fails if BLS shortens a range.
- IRS SOI districts: 2018-2023 (2017 is published, but its guide names no Congress; nothing earlier is listed).
- CVAP districts: releases 2016-2024, each linked to the Congress its file names. 2009-2015 have no district file.
- USAspending district totals: FY2008-2026 (the API refuses earlier years), all on 119th-Congress district codes.
- House financial disclosure indexes: 2008-2025 loaded with the existing command.

**Lobbying bill links v2 and a false refresh alarm (2026-12-22).**
- `mart_lobbying_bill_links` v2: "U.S. 232" no longer matches Senate bill 232; a Congress written next to the citation is
  used; when the text names another Congress elsewhere the citation is kept as `ambiguous_congress` and never linked.
  `congress_basis` records which rule applied. Not extracted (known gap): "S 1234" without a period, and lists like "H.R. 1, 2".
- The daily `refresh-congress` was flagged as a repeated failure but only exited 2 (partial): GovInfo's 119th H.R. archive
  lacked two bills its own list names (`BILLS-119hr11444ih`, `BILLS-119hr11460ih`). A partial refresh is now flagged only
  after 7 runs without a clean one; real failures are flagged as before.

**Wave 3–4 expansion completed (2026-12-22, PRs #241, #242, #246, and Phase 8D):**
- **Full-history FEC summaries (1980–2026, PR #241):** Wrote charter `inventory/charters/fec.campaign_finance.yaml`,
  fixed pre-2000 `ccl` HTTP 404 publisher limit (`default_families_for_cycle`) and embedded NUL bytes in FEC 1994 `cm94.zip`.
  Loaded all 24 even cycles (1980–2026) live; `mart.mart_member_campaign_finance` now holds **10,455 rows** across
  **1,533 BioGuide-linked Congressional members** (**24 cycles, 1980–2026**, **\$25.36B** receipts, 11/11 dbt tests).
- **Stale economic/local/award datasets refreshed:** Refreshed `treasury.yield_curve` (3,402 measurements), `fred.series`
  (34 series / 215,163 observations), `bls.cpi` & `bls.laus` (6 series / 720 observations), `local.nyc_council` (200 bills),
  and `usaspending.awards` (200 awards) — all 6 cleared from command-center stale alerts.
- **Unified organization spine & portable FEC `pas2` (PR #242 + v2 correction below):** Added `mart.mart_organization_overview`
  and portable `FecPas2Connector` (`research-db load-fec-pas2`, PostgreSQL `COPY` staging; verified live on 2026: **265,442**
  rows in 29s). Note: see v2 correction immediately below for `mart.mart_member_pac_transfers` transaction-type separation.
- **Full-year IRS Form 990 COPY loader & Senate LDA bill linking (PR #246):** Wrote charters
  `inventory/charters/irs.form_990_nonprofits.yaml` and `inventory/charters/senate.lda_lobbying.yaml`. Upgraded
  `Irs990Connector` (`research-db load-irs-990 --all-rows`) to PostgreSQL `COPY` set-based upserts; loaded full 2025 TEOS
  index live (**748,906** returns, **670,359** new EIN orgs in 4m47s). Live marts: `mart.mart_nonprofit_organizations`
  (**670,859** EIN orgs, **748,906** filings), `mart.mart_organization_overview` (**674,329** canonical orgs, **749,306**
  linked evidence records, 12/12 dbt tests), and `mart.mart_lobbying_bill_links` / `mart.mart_lobbying_filings`
  (deterministic `H.R.`/`S.` bill-citation linking, `reliability_tier='estimated'`, 16/16 dbt tests).
- **Bill clause citations & appropriations (Phase 8D):** Confirmed **943,322** GovInfo BILLS XML clause chunks already live
  across Congress 113–119 (**137,544** bill-text versions, including **138,389** clauses in the 119th Congress). Added
  deterministic U.S.C., Public Law, and dollar-appropriation extractors (`ingestion/bill_clause_citations.py`, unit tests)
  and read-only view `mart.mart_bill_clause_citations` (verified live on 119th Congress H.R. 1: **6,532** citations in
  0.54s — 4,069 dollar amounts, 2,033 U.S.C., 430 Public Law; 7/7 dbt tests).

**2026 public laws loaded; restore drill no longer leaks disk (2026-12-22).**
- The operator approved keeping itemized FEC `pas2` data loaded and published.
- `backfill-govinfo-collection --collection PLAW` for 2026 loaded 89 of 90 listed laws and `CDOC` 93 of 95
  documents; `PLAW-119publ144`, `CDOC-119hdoc212` and `CDOC-119hdoc213` have no metadata record at GovInfo yet and are
  retried on the next run.
- `mart_member_pac_transfers` v2 is live (1,760,700 rows, 1,531 members): $5.57B contributions, $2.59B independent
  support, $6.80B independent opposition; 14/14 dbt tests. The rebuild took 27 minutes on a busy server; cause not examined.
- `scripts/ops/restore_drill.sh` removed its container but not its anonymous volume, leaving 5-11 GB on the Docker disk per
  drill (three found, 28.5 GB). It now uses `docker rm -f -v`.

**Correction: `mart_member_pac_transfers` v1 totals were wrong (2026-12-22).**
- v1 (PR #242, "$15.87B transferred to members") added every FEC `pas2` transaction type together. For linked members,
  2000-2026, that included about $6.8B spent AGAINST them (24A) and $2.6B of outside spending for them (24E); actual
  contributions (24K, 24Z) are about $5.6B. Do not quote the v1 figure.
- v2 has one column per kind of money and no combined total, excludes memo rows from amounts (63,137 rows, about $225M),
  uses real dates (v1 compared MMDDYYYY as text; 245,324 rows had first and last dates in the wrong year order), and reads
  only the newest archive per cycle, so an FEC refresh no longer doubles a cycle.
- Checked read-only on live data: 2004 and 2024 transaction counts equal v1 (202,338 and 568,512).

**Command-center timer installed and verified on the server (2026-12-20).**
- Installed `~/.config/systemd/user/od-command-monitor.{service,timer}` from the repo templates and enabled the
  timer (daily 06:30 UTC, up to 10 minutes delay; next run 06:37 UTC on 2026-12-20). A manual start of the service
  succeeded: `runs alert` fired 8 new alerts (the 8 stale datasets listed above) into `logs/alerts.jsonl`,
  `runs status` wrote `logs/command-status.html` (8 anomalies, 53 datasets), and `runs prune --keep-days 90`
  deleted 0 commands and 0 spans.
- Both repo service templates now call `%h/.local/bin/uv` explicitly (the refresh template already needed this
  on the server): a systemd user manager's `PATH` does not include `~/.local/bin`, so `/usr/bin/env uv` fails.
- Reinstalling/upgrading the units copies the templates; no secret is stored in the units. The timer runs from
  the main checkout `%h/workspace/opendiscourse`, so that checkout needs `runs alert` (merged in #234) on its
  current branch when the timer fires.

**Wave 2 started: committee reports, public laws, congressional documents (2026-12-20).**
- New Connector `govinfo.collection` (`backfill-govinfo-collection --collection CRPT|PLAW|CDOC`): GovInfo sitemap + MODS +
  text rendition into `core.document` (`govinfo_crpt`, `govinfo_plaw`, `govinfo_cdoc`) and `core.document_chunk`. Bills link
  only by the congress/type/number in MODS `<bill>`; BioGuide ids only for members. Resumable (packages already loaded are skipped).
  Charter `inventory/charters/govinfo.collection.yaml`. Publisher limits verified: CRPT and PLAW sitemaps start 1995, CDOC 1862.
- **Publisher trap found:** GovInfo serves a missing rendition as an HTTP 200 error page (PLAW `/xml/` path returned an
  identical 44 KB error page for every law). The client now drops responses with the not-found marker, PLAW text comes from
  `/html/`. The 175 PLAW 2024 rows first loaded with the error page were wiped (derived rows) and reloaded: text 1.3 KB to 3 MB, 4,051 chunks.
- Also merged: GovInfo providers retry dropped connections (#230); CREC accepts granules dated after their package (#231).
- Running: full PLAW, CRPT, CDOC loads (log `/tmp/gicoll.log`), old bills 93rd-105th, House votes 1990-2002, hearings 1991-2026, debates 1994-2026.

**SQL-batch spans recorded automatically (2026-12-20).**
- Bulk SQL writes now appear in the command tree as `kind=sql` spans: every `executemany` and `COPY`, and any
  single statement affecting at least 1,000 rows. Captured at the database boundary for both raw psycopg
  connections (`db.connect`) and SQLAlchemy sessions from the shared engine; the span stores operation, table,
  input rows and affected rows, never bound values. `spans.flush` pauses tracing so diagnostic writes never record
  themselves, and a tracing error never changes a query. Not retroactive: commands run before this merge have no
  SQL spans.
- Tests: `tests/test_sql_trace.py` (parser unit cases plus cloned-database tests for executemany, COPY, large
  execute, error status, SQLAlchemy sessions and the flush pause).

**Command-center freshness coverage and alert hook (2026-12-20).**
- The stale-dataset check now assesses every cadence wording used in the inventory and contracts except
  `backfill` / `historical_backfill`, which have no refresh expectation and stay unassessed on purpose. A test
  fails if a new snippet wording appears without an allowance or an explicit unassessed classification. Live
  result: 8 stale datasets — `bls.cpi`, `bls.laus` (135 days, monthly allows 45), `congress.legislation` (135 days,
  `daily_when_in_session` allows 30), `congress.voteview` (85 days, `as_votes_occur` allows 45), `fred.series`
  (135 days, provider release schedule allows 120), `local.nyc_council` (4 days, daily allows 3),
  `openstates.legislation` (138 days, `daily_during_sessions` allows 30), `treasury.yield_curve` (122 days,
  business-daily allows 7). Only 1 loaded dataset is still unassessed (`congress.congress_gov_bills`, `backfill`).
  `backfill-govinfo-collection` also flagged as a 4-failure streak while the data-loading session was still building
  it; that is the flag working, not a lasting defect.
- `research-db runs alert [--days 30] [--file PATH] [--json]` is the file/log alert hook. It keeps the set of
  already-alerted anomalies in `<file>.state.json`, appends a JSON line only when an anomaly fires or resolves, and
  writes an `alert` event to the telemetry log; writes are locked and the state is replaced atomically. A file
  failure is reported and exits nonzero; it never invents a partial alert. Webhook delivery is in the block above.

**Command-center checks scheduled (2026-12-20).**
- Added Linux systemd user templates `scripts/ops/od-command-monitor.{service,timer}`: daily 06:30 UTC (plus up to
  10 minutes delay), `Persistent=true`. The service runs `runs alert`, `runs status --out logs/command-status.html
  --force`, then `runs prune --keep-days 90`; facts and retained evidence are untouched. Non-Linux installs call
  the same three commands from cron or the Task Scheduler. Documented in `docs/telemetry.md`.

**Command-center fixes after the live run (2026-12-20).**
- `runs anomalies` called every started-without-finish command "unfinished", so three live loads and two `mcp-run`
  servers showed up as anomalies. Now a start is only `crashed_command` when its recorded process id no longer
  exists; live pids are listed as running, starts from before pids were recorded are listed as liveness-unknown,
  and `mcp-run` servers (which run until stopped) are skipped. `command_started` now records the process id.
- **Test leak fixed:** `test_command_tracker.py` let the span flush write test commands (`run-report`, `bad`,
  `load`, `a`, `b`) into whichever database was configured - locally the live command ledger. The tests now stub
  the flush, and the 12 rows those two local test runs created were removed from the live ledger (no retained
  evidence or facts touched). CLI output for `runs prune` now prints the rows that invocation actually deleted.
- Review fixes from the first PR: row-count baseline uses succeeded runs only; freshness and stale use the same
  unrounded age; the status file is created exclusively unless `--force`; the prune deletes and counts exactly
  what this call removed.

**Forbidden `markets` provider removed from `inventory/sources.yaml` (2026-12-20).** The Wave 0 cleanup
item asked for `markets` not to be registered at all; its two datasets stay listed as `excluded` in
`inventory/candidate-datasets.yaml` with the reason (no market-price data), so the board still shows them
as excluded rather than dropping them.

**Work in flight (concurrent sessions, 2026-12-20).** Do not edit the same files.
- **Data-loading session (main checkout, uncommitted edits):** GovInfo collections (`govinfo.collection` loader,
  contracts, charters, `cli.py`, `inventory/sources.yaml`) for committee reports and public laws; earlier
  `sync-congress-bills` 93rd-105th, `sync-votes` House 101st-107th and `load-govinfo-hearings --full-year`
  1991-2026 processes are still running against the live database. Its next steps include verifying those loads,
  linking votes to bills, then Federal Register/eCFR and more geography.
- **Geography session (`feat/tiger-small-areas-2020` worktree `../od-wt-small-areas`):** TIGER tract, block
  group, block, PUMA and place layers for 2020 (`tiger_bulk.py`, `tiger_load.py`, `providers/census.py`,
  `tests/test_census_bulk.py`).
- **Monitoring and reporting session:** command-center work only. Merged: monitor/anomalies/status/prune,
  pid-based unfinished classification, removed the forbidden `markets` provider, cadence coverage + file/log alert
  hook, the `od-command-monitor.{service,timer}` templates, SQL-batch spans at the database boundary (#237), and
  the timer install with the `%h/.local/bin/uv` template fix. Applied migration `d3c8b5a1f927` (additive:
  `ingest.command_run` and `ingest.span`) to the live database on 2026-12-20, so `research-db runs ...` works
  there; commands that ended before that wrote no ledger row. Next: alert delivery beyond file/log (webhook).

**Command-center follow-ups: anomaly flags, status page and retention (2026-12-20).**
- `research-db runs anomalies [--days 30] [--json]` compares each thing with its own history: a latest command
  much slower than its recent median (3+ prior successes, at least 30 s and over 2x), a command whose recent
  runs all failed (2+ in a row), a load whose latest `rows_parsed` (or `rows_inserted` when parsed is not
  reported) is over 2x its usual count, a dataset past the cadence its catalog row states, a run left `running`
  over 24 h, and a logged command that started and never finished. Lower-than-usual row counts are deliberately
  not flagged: idempotent reruns, incremental updates and re-packing a few tables legitimately write less.
  Cadence wordings the check does not understand are listed as "not assessed" (never silently passed).
- `research-db runs status [--out command-status.html] [--force]` writes one self-contained static HTML page
  (inline CSS, no scripts or external assets, every value escaped) with anomalies, recent commands and
  dataset freshness. Existing files are not overwritten without `--force`.
- `research-db runs prune [--keep-days 90] [--dry-run]` deletes command history older than the window (spans
  cascade; facts untouched); minimum 7 days. Live run now: 4 stale datasets by their own catalog cadence
  (`bls.cpi`, `bls.laus` 135 days; `treasury.yield_curve` 122 days; `local.nyc_council` daily, 3.5 days);
  18 loaded datasets have cadence wordings not assessed; no command anomalies yet (the ledger starts today).
- **Open:** scheduling `runs prune` and `runs alert` with the daily refresh timer. (The file/log alert hook, cadence
  coverage and SQL-batch spans are done in the 2026-12-20 blocks above.)

**Command history in the database (2026-12-20, migration `d3c8b5a1f927`).**
- New `ingest.command_run` and `ingest.span` (migration `d3c8b5a1f927`, after `c9a5e3b7d146`); `research-db runs list|errors|slowest|show` reads them. Every command and every connector run and HTTP call is recorded as a nested, timed step, written at command end and best-effort. Documented in `docs/telemetry.md`; Master Plan section 7 is now partly built.
- **Open:** anomaly flags (rolling baseline, row-count band, stale source vs cadence), the static HTML status report, an alert hook, SQL-batch spans in loaders, and a retention/pruning rule for `ingest.span`.
- Failed-load review (2026-12-20): of 51 failed runs, 47 were later superseded by a success on the same dataset. Real, still-open gaps: the 2013 ACS housing PUMS archive (`census.acs_housing_archive`, fails closed on unknown byte size) and the old OpenStates legislation run. The 5 failed Congress.gov artifacts were HTTP 500s from the provider during a live load.

**Wave 1 started: congressional district boundaries for every Congress (2026-12-20).** `research-db load-historical-districts` loads the UCLA/Lewis dataset (MIT licence, cite Lewis, DeVine, Pitcher, Martis 2013): 118 retained zips (2.8 GB), **38,696 boundaries for the 1st-118th Congress**, all valid polygons, plus the 444 official 2024 (119th) rows from before. District key is state FIPS + 2-digit district; `boundary_vintage` = first year of the Congress; `valid_from`/`valid_to` carry Congress dates. Early-Congress `DISTRICT = -1` is kept under key `SSn1` (meaning UNVERIFIED). Unblocks IRS SOI 118th linking, per-Congress district joins for votes, money, and spending. Not yet done in Wave 1: tract/block group/block/PUMA/VTD/ZCTA vintages, state legislative vintages, relationship-file crosswalks per Congress.

**Wave 1: 2020 small areas loaded (2026-12-20).** `research-db ingest tiger-bulk-*` (plan `tiger-small-areas-2020`, PR 233) downloaded 221 state ZIPs (1.9 GB, retained) from the Census Bureau TIGER2020 directories and loaded **85,528 tracts, 242,747 block groups, 2,487 PUMAs (PUMA20) and 32,188 places** at `boundary_vintage` 2020; staged counts equal loaded counts. Licence: U.S. government work, no copyright (TIGER/Line 2020 Technical Documentation, section 1.2); Census asks to be cited. Nothing was wiped; the first stage run timed out and was resumed (insert is idempotent). Still not done: 2010 tract/BG/PUMA, tabulation blocks (9.9 GB, only if a query needs them), state legislative before 2024, VTD (source unverified), county/state/ZCTA before 2016, relationship files for other Congresses.

**Ledger and data defects closed (2026-12-19, operator approved).**
- ACS 2024 tables B17009 and B25005: the retained files were 247-byte "Request Rejected" pages. Fresh downloads from the Census Bureau registered as artifact version 2 (46,281,955 and 11,432,673 bytes, equal to the published sizes); version 1 and its file stay as evidence. `pack-acs-districts --release-year 2024 --table B17009 --table B25005` then packed 880 rows (444 districts, 206,032 cells), 0 failed.
- Stuck run `openstates.dump` (started 2026-12-17, no live process) closed with `expire-stale-runs --dataset openstates.dump`; nothing deleted. Still open from the Wave 0 list: `markets` source registration; 16 `skipped` housing artifacts.

**Official votes widened to the 101st Congress (2026-12-19).** `FIRST_VOTES_CONGRESS = 101` (Senate menus verified from 1989, House Clerk XML verified from 1990; House 1989 files do not exist, reported as not published). Trial: Senate 107th loaded 633 roll calls, 63,300 member votes, 0 unresolved LIS ids, 5 with an empty normalized result (reported, loaded as published). Background run: Senate 101-106 then House 101-107 (`research-db sync-votes`). Congressional Record backfill and Congress.gov 93rd-105th bill crawl also still running; check `research-db run-report`.

**Command center (2026-12-19, PR #219).**
- Every `research-db` command now records start, finish, duration, exit code, redacted arguments (secrets and URL credentials/query strings removed) and a failure trace tail to the telemetry log; `research-db command-report` shows totals, failures, slow and unfinished runs. Entry point is `command_tracker.main`; no migration, no database needed. Documented in `docs/telemetry.md`.
- **Open:** a database-backed copy of command events for cross-machine history, a dashboard/alerting layer, and direct `python -m` module runs are not covered.

**Debates and old-bill backfill started (2026-12-19).** Decision: one database, PostgreSQL only (ADR 0007 amended, compression options listed). New `research-db backfill-govinfo-record --from-year Y --to-year Y` loads every Congressional Record issue (resumable; PDFs not kept, publisher checksum/size recorded, text chunked into `core.document_chunk`); 2024 run in progress. `sync-congress-bills` for 93rd-105th running (Congress.gov API, about 10 bills/min, about 9 days; resumable). Charters added under `inventory/charters/`. Not verified: GovTrack/BICAM as faster bulk sources.

**Operating mode changed: coverage-first (2026-12-19, operator).** Audit, mindset, 8-wave plan, link model, storage tiers and command-center design are in `docs/MASTER-PLAN.md`; decision in ADR 0007; rules in `AGENTS.md` "Operating mode" (standing approval for official-government downloads up to 100 GB per source with a 300 GB free-space floor; licensed/non-government sources still ask). Audit findings: bills/votes only 108th-119th (Voteview all), boundaries 2024 only, ACS 2021-2024 only, FEC staged not promoted, LODES one state. **Next:** Wave 0 (command center, charters, cold-tier base, bootstrap profiles, three defect fixes) then Wave 1 geography spine. Unverified items are labelled in the plan and are confirmed at each wave's capacity preview.

**Database tests on macOS and Windows in CI (2026-12-19, PR #217).**
- New CI job `portable-db` runs `pytest -m "db or integration"` (490 tests) against a locally installed PostgreSQL 17 + PostGIS: macOS via the Postgres.app cask (Homebrew's PostGIS is built for a different PostgreSQL version), Windows via the Chocolatey `postgresql17` package plus the pinned OSGeo `postgis-bundle-pg17-3.7.0x64.zip`, with local trust auth on that throwaway runner. Both pass. Needs no Docker.
- Third-party downloads can break this job (Chocolatey, OSGeo, Postgres.app); if it flakes, pin or mirror them rather than ignoring it.
- **Open:** a clean-machine run of `docs/citizen-checkout.md` on Windows/macOS; `scripts/ops/*` stay Linux-only.

**Story 10.11 done: USAspending award totals by congressional district, FY2021-2025 (2026-12-19).**
- Source verified live: the public `spending_by_geography` endpoint (district layer, award level) returns publisher-aggregated obligations (`aggregated_amount`) and outlays (`total_outlays`) per district in one call (about 442 rows, a few hundred KB; about 1 MB per fiscal year). District codes are 4-digit and match our 119th-era geographies exactly, so `district_basis = publisher_direct` (no crosswalk). The 200-award pilot (`usaspending.awards`) is unchanged; the optional `usaspending-orm` adapter was not needed because the direct endpoint covers district totals.
- `research-db load-award-districts --fiscal-year Y [--both-scopes]` (Connector `ingestion/award_district.py`, source `usaspending.award_districts`) retains each raw response and loads 5 award groups (contracts, grants, direct payments, loans, other) for place of performance into new `fact.award_district_total` (migration `c9a5e3b7d146`): about 2,200 rows per year, 11,000+ rows for FY2021-2025. Obligations and outlays are separate columns, never summed. Rows are dated snapshots.
- Verified: every loaded row equals its retained response; AL-01 FY2025 contracts $8.25 B obligated and CA-13 grants $406.3 M equal a fresh API call; rerun inserts 0. Spending the publisher cannot place in a district comes back as one empty-code row per group (for example $1.58 M of FY2025 contracts); it is reported in the load result and kept in the retained file, not loaded. Negative totals (deobligations, for example FY2022 loans) are published and kept.
- **Unverified, recorded in the contract:** the API contract does not say whether a district is the original or the current one on the award, nor the exact definition of award-level `total_outlays`. A same-day refetch changed one NJ-06 outlay value by one cent; both responses are retained, and the load keeps the first for a snapshot date.
- Not done: no mart columns; recipient-location scope loaded only on request (`--both-scopes`); award-level district assignment from the pilot is separate.
- **Loop memory:** 10.11 done. Next: 10.12 GAO CPF/CDS (person_join gated). Then statewide LODES (approval), 118th boundaries for IRS SOI, mart columns for LODES/USAspending/IRS. Open: corrupt B17009/B25005 re-download, stuck OpenStates run, `markets` provider.

**Portable upstream bootstrap and MCP launcher (2026-12-19).**
- New `research-db bootstrap-upstream` and `research-db mcp-run <name>` (`upstream.py`) replace the bash logic of `scripts/bootstrap_upstream.sh` and `scripts/mcp_run.sh` (now thin wrappers); `.mcp.json` calls `uv run research-db mcp-run` instead of `bash -lc`. Pinned MCP SHAs unchanged; a test checks they appear in `docs/mcp-servers.md`. Live run cloned all five checkouts in ~10 s.
- `scripts/ops/*` (backup, restore drill, Postgres tuning, systemd units) stay Linux-only by design; documented in `docs/citizen-checkout.md`.
- **Open:** `.mcp.json` change takes effect when a client restarts its MCP servers; DB tests off Linux; clean-machine Windows run of the checkout guide.

**Windows and macOS fast lane in CI (2026-12-19, PR #214).**
- New required CI job `portable` runs `ruff` and the fast tests on `windows-latest` and `macos-latest` without bash; both pass. It found and fixed real Windows bugs: `ingestion/bulk.py` imported `fcntl` (new shared `file_lock.py` now serves it and `rate_gate.py`), and `artifact_storage` linked/deleted staging files while still open (WinError 32; handles are now closed first). Tests that need Docker/PostgreSQL tools, bash or GNU `stat` (`test_backup_mirror`, `test_restore_drill`, pg_restore lookup) skip off Linux; `tests/conftest.py` sets `PGCONNECT_TIMEOUT=3` so a missing database fails fast.
- Index review (9B, no change): `fact.acs_bulk_estimate_lookup_idx` (24 GB) and `fact.business_pattern_lookup_idx` (2 GB) show zero scans only because nothing reads those tables yet (district marts read `cbp_district_estimate` and packed tables); `EXPLAIN` shows they are the only access path by area, so they stay. Revisit if the old tables are retired.
- **Open:** database tests (`just check-db`) still run on Linux only; the ops scripts (`scripts/ops/*.sh`, `bootstrap_upstream.sh`) are bash-only; a clean-machine run of `docs/citizen-checkout.md` on Windows has not been done.

**Story 10.10 trial done: LEHD LODES jobs by congressional district, Alabama 2022 (2026-12-19; operator approved a one-state trial).**
- Source (LODES version 8, 2020 blocks) verified at the publisher; the crosswalk carries `stcd119`, the 119th-Congress district per block, so district aggregates join our 2024 boundaries directly (unlike IRS SOI). Alabama files: crosswalk 3.2 MB, workplace 0.9 MB, residence 2.7 MB, commute pairs 10 MB. California commute pairs alone are 96 MB. **Licence is unconfirmed**: the technical document read states none; recorded in the contract.
- `research-db load-lodes --state al` (Connector `ingestion/lodes.py`, source `census.lehd_lodes`) retains the four files and loads, into new `fact.lodes_district_measure` and `fact.lodes_district_flow` (migration `b8f4d2a6c935`): 644 workplace/residence measure rows and 490 home-to-work flow rows for 7 districts. Rerun inserts 0. A block missing from the crosswalk, a duplicate block, a negative count or a district with no 2024 boundary fails the load.
- Verified: workplace jobs 1,975,919, residence jobs 2,018,108 and commute-pair jobs 1,890,237 equal the source file totals; an independent recount of one industry measure (CNS07) matches in all 7 districts. AL-01: 249,050 jobs located there, 281,889 workers living there.
- Semantics: the Census adds synthetic noise to LODES block counts; district sums are the intended use. Flows are only jobs with home and workplace both in the state (cross-state commutes are a separate aux file, not loaded). The `blocks` column counts blocks with a non-zero count for that measure.
- Not done: other 49 states + DC (each needs approval; size not yet totalled), and no mart columns yet.
- **Loop memory:** 10.10 trial done, statewide expansion pending approval. Next: 10.11 USAspending district flows, 10.12 GAO. Open: 118th boundaries for IRS SOI, re-download of corrupt B17009/B25005, stuck OpenStates run, `markets` provider in sources.yaml.

**Portability fixes and index/schema audit (2026-12-18, branch `chore/portability-and-index-audit`).**
- No source file hardcodes `/mnt/storage/...` any more: legacy-cache readers (`audit.py`, `legvalidate.billstatus_root()`, `fec_bulk.legacy_root()`) use the optional `LEGACY_LAKE_ROOT` setting (`config.legacy_lake_path`); unset means "nothing found" or a clear error, never a default path. A test fails if `/mnt/storage` reappears in `src/`.
- `rate_gate.py` no longer fails to import on Windows (`fcntl` on POSIX, `msvcrt` on Windows; the Windows branch is untested here).
- New read-only `research-db schema-audit [--json] [--limit N]` (`schema_audit.py`, SQL in `repositories/schema_audit.py`, catalog statistics only, no table scans). First live run, headline findings (all unreviewed, nothing changed): 98 foreign keys without a covering index (most are provenance columns `source_artifact_id`/`source_payload_id`; ones worth a look: `fact.acs_bulk_estimate.geography_id` 281M rows, `fact.business_pattern.geography_id`, `core.bill.legislative_session_id`, `core.roll_call.legislative_session_id`, `core.person_identifier.person_id`, `core.bill_document.document_id`); 7 unused indexes >= 8 MB, led by `fact.acs_bulk_estimate_lookup_idx` (23.6 GB) and `fact.business_pattern_lookup_idx` (2.0 GB); 0 duplicate indexes. Statistics-reset date is unknown, so "unused" is unproven; do not drop anything without a representative query run.
- **Open:** CI still runs on Linux only (no Windows/macOS job); `scripts/ci/*.sh`, `bootstrap_upstream.sh` are bash only; decide on index migrations separately (schema-change skill, adoption-safe).
- Decision recorded: stay on PostgreSQL (ADR 0001); DuckDB/Parquet is an optional export format, not a replacement.

**Story 10.9 done: IRS SOI congressional-district tax statistics, tax year 2023 (2026-12-19).**
- Verified at the publisher: IRS lists district data for tax years 2017-2023; 2023 has a CSV (about 7.8 MB, 4,801 rows x 167 columns) and a documentation guide. **The guide states districts are based on the 118th Congress, not the 119th.** So rows are keyed by state and district code with `congress=118` and are deliberately NOT linked to our 119th-Congress district geographies or marts: a join would misassign people in states that redistricted. Linking needs a 118th boundary vintage (TIGER CD118) first; that is not loaded.
- `research-db load-irs-soi-districts` (Connector `ingestion/irs_soi.py`) retains the CSV and guide, refuses a guide that names another Congress, and loads every published numeric cell long-form into new `fact.irs_soi_district_value` (migration `a7e2c9d4f163`): 782,563 rows = 4,801 rows x 163 variables (119 MB); rerun inserts 0. Reconciled: 436 districts (435 voting plus the District of Columbia), 44 state totals, 1 national total. District code `00` is the state total when a state has other districts, and the single at-large district otherwise.
- Verified: per-district bracket rows sum to the all-brackets row for returns (N1) in every district; 1,800 random cells match the source exactly. AL-01 2023: 315,390 returns, AGI $23.79 B.
- Semantics kept: the IRS excludes items with fewer than 20 returns and the file shows them as 0, so a 0 may be a true zero or an excluded cell; loaded as published. AGI bracket codes run 0 to 9 in the file although the guide lists a 10th (`$1,000,000 or more`); noted, not reconciled.
- Not done: no district-mart columns (blocked on the 118th link above). `fact.irs_soi_district_value` is rebuildable and left out of the backup rows.
- **Loop memory:** 10.9 done, mart link pending a 118th-Congress boundary vintage. Next: 10.10 LODES (multi-GB; send size and licence table for approval before downloading), 10.11 USAspending flows, 10.12 GAO. Consider a small story to load TIGER CD118 so IRS SOI and other 118th-based sources can be linked.

**Story 10.8 done: County Business Patterns by congressional district, 2023 (2026-12-18).**
- Verified at the publisher: the CBP 2023 page lists a "Congressional District File" `cbp23cd.xlsx` (639,082 bytes). Its own header states the 119th Congress and 2017 NAICS, so it sits on the 119th/2024 boundaries (the connector refuses any other Congress). Direct district rows, no county/ZIP crosswalk; existing county CBP untouched. Contract `censuscbpdistrict`, field checklist `inventory/fields/census.cbp_district.yaml`, roadmap `census.cbp` stays `partial` (county + district).
- `research-db load-cbp-districts` (Connector `ingestion/cbp_district.py`) loads 9,115 rows (437 districts x 2-digit NAICS sectors incl. the all-sectors total) into new `fact.cbp_district_estimate` (migration `f1d9b4c27a85`); rerun inserts 0. At-large `00` rows map to the district geography (DC to `1198`, Puerto Rico to `7298`, others to `..00`). All 437 resolve to a 2024 boundary.
- Semantics kept: values are noise-infused counts with flags G (<2%), H (2 to <5%), J (>=5%), not suppressed cells. Statewide employers are in no district (slight understatement).
- Verified: AL-01 total 16,154 establishments, 221,498 jobs, $10.52 B annual payroll equals the source; 800 random rows match exactly.
- `mart_congressional_district_period` gains establishments, employment, annual payroll with noise flags, a by-sector JSON and the CBP source artifact, same grain. 437 of 441 districts have CBP. 7/7 dbt tests pass. `fact.cbp_district_estimate` is rebuildable and left out of the backup rows.
- **Loop memory:** 10.8 done. Next: 10.9 IRS SOI by congressional district (verify the tax year and the file's district vintage first), then 10.10 LODES (multi-GB, needs a size and licence table for approval), 10.11 USAspending flows, 10.12 GAO.

**Story 10.7 done: Census CVAP loaded for districts and added to the district mart (2026-12-18).**
- Source verified at the publisher: official 2020-2024 5-year ACS CVAP special tabulation, one zip (59,056,628 bytes, released 2026-01-30, 612 MB unpacked) plus technical documentation PDF. Contract `censuscvap`, field checklist `inventory/fields/census.cvap.yaml`, roadmap `census.cvap` -> `partial` (verified).
- `research-db load-cvap` (Connector `ingestion/cvap.py`, provider `providers/cvap.py`): retains the whole zip with its checksum in `DATA_ROOT`, loads CD (440 districts), SLDUC (1,964) and SLDLC (4,879), 13 race/ethnicity lines each, into new `fact.cvap_estimate` (migration `e6c3a8d1b472`): 94,679 rows = parsed = stored; rerun inserts 0. A GEOID with no 2024 boundary, a missing line or a non-numeric cell fails the load. Other layers (block group, tract, place, county, MCD, state, nation) stay retained but unloaded.
- Verified: AL-01 CVAP 559,435 +/- 2,209 (voting-age 570,378) equals the source; 1,200 random rows across the three layers match the source exactly. Source quirk: 19 line-1 rows have CVAP slightly above voting-age or citizens above total (largest excess 6 people, all inside the margins, plus zero-population `ZZ` areas); loaded as published, not corrected.
- `mart_congressional_district_period` gains voting-age, CVAP, CVAP share of voting age (Census proportion margin), a per-line JSON and the CVAP source artifact, without changing its grain. 437 of 441 districts have CVAP (the 4 territories do not). 7/7 dbt tests pass.
- `fact.cvap_estimate` is left out of the backup rows (rebuildable; it points at left-out boundaries).
- **Loop memory:** 10.7 done. Next: 10.8 County Business Patterns district facts (verify the CBP congressional-district vintage and file first; existing county CBP is already loaded), then 10.9 IRS SOI.

**Story 10.6 done: `mart.congressional_district_period` proven; gate `slice_proven` is open (2026-12-18).**
- Three dbt marts: `mart_district_metric_value` (district x metric, 5,328 rows = 444 x 12; value, Census-rule margin of error, status ok/missing/zero_denominator, source artifact ids), `mart_congressional_district_period` (division x 119th boundary x 2020-2024 ACS window, 441 rows: 437 complete, 4 none = territory delegate districts, which the ACS district tables do not cover; metrics as JSON, coverage status, source artifacts, caveat), `mart_district_members` (membership -> post -> division -> 119th boundary, BioGuide id, term dates; 452 rows over all 441 districts, extra rows are mid-term changes). 16/16 dbt tests pass.
- Checks: SQL metrics equal the Python evaluator on all 5,328 values (0 mismatches). Component rows in the metric model are generated from `inventory/district-metrics.yaml`; a test fails if they drift. Names are display only; no name joins.
- The 3 Census `ZZ` undefined areas have ACS rows but no division, so they are not in the period mart (zero population: proportions give `zero_denominator`).
- Metrics are descriptive and the mart says so (caveat column); 5-year windows are not annual change.
- **Opens:** the next district sources may now be built, each with a written source contract and a capacity preview first: CVAP (10.7), CBP (10.8), IRS SOI (10.9), LODES (10.10), USAspending district flows (10.11, partly done), GAO CPF/CDS (10.12, gated). Multi-GB downloads still need operator approval.
- **Loop memory:** Stories 10.1-10.6 done. Next: 10.7 CVAP source contract and size preview.

**Story 10.5 done; Story 10.4 packing bug found and fixed (2026-12-18).**
- **Bug in PR #207, now fixed:** the packer assumed all estimate columns precede all margin columns. Census files interleave them (E001, M001, E002, M002 ...), so every multi-field table in the first live load was misaligned (single-field tables were right). Found when the first metric values were absurd (98% unemployment). Fix: column positions come from the header; tests use the real layout. **Wiped:** all 205,152 derived `fact.acs_table_row` rows (release 2024), then reloaded 205,152 rows from the retained files (rerun inserts 0). Retained raw files untouched. Verified: 3,284 cells in 25 random tables x 4 districts match the source file exactly (0 mismatches).
- **Story 10.5:** `inventory/district-metrics.yaml` (12 metrics: population, age, income, poverty, education, unemployment, foreign-born, Hispanic share), `district_metrics.py` (registry validation, Census margin-of-error rules, missing/zero-denominator handling, project-convention precision bands), `research-db district-metrics --validate | --district 0101`. Registry validates against the live field catalog. Example AL-01: poverty 14.2% +/- 0.5, unemployment 4.4% +/- 0.3. Metrics are descriptive; 5-year windows are never treated as annual change.
- Still open: B17009 and B25005 retained files are 247-byte rejection pages (need a new download version); 16 skipped housing artifacts.
- **Loop memory:** next is Story 10.6 (mart.congressional_district_period), the permission gate for CVAP, IRS, LODES and the other district sources.

**Story 10.4 done: packed 2024 ACS congressional-district facts (2026-12-18).**
- New `fact.acs_table_row` (LIST-partitioned by `release_year`, 2024 partition only; migration `d4b7e2a9c6f1`), view `fact.acs_table_row_field` (one row per estimate/MOE field), nullable `source_artifact_id`/`source_ordinal` on `catalog.dataset_field`. `research-db pack-acs-districts` packs the retained 2024 Detailed Table files (no download); estimates and MOEs are arrays in catalog field order with `field_order_sha256`; Census sentinels (-555555555 family), blanks and symbols become NULL. A district without a 2024 boundary fails the table. Reads only through `ingest.current_artifact`, size-checked against the registered byte count.
- Live result: 205,152 rows = 205,152 parsed, 485 tables x up to 440 districts (144 MB; scalar layout was ~375 B/fact). Rerun inserts 0. Spot check: district 0101 B19013_E001 = 66291, MOE 1260, same as the source file. 444 district geographies exist; the 4 with no ACS rows are the territory delegate districts (60, 66, 69, 78), not in ACS.
- 18 `...PR` tables hold 1 row (Puerto Rico only, correct). B25066, B08136, B25080 and B12007 hold 291-437 districts; their retained files match Census's published byte sizes, so Census publishes fewer districts for them.
- **Defects found, not fixed:** retained files `acsdt5y2024-b17009.dat` and `acsdt5y2024-b25005.dat` are 247-byte "Request Rejected" HTML pages registered as downloaded (Census sizes: 46,281,955 and 11,432,673 bytes). Packing fails closed on them (reported in `failed`). Retained evidence is not overwritten; they need a fresh download as a new artifact version. Also: 16 artifacts are `skipped` (B25001-B25004, B25010, B25034, B25035, B25064, B25070, B25071 and others, handled by the housing archive path), `B18121` has no field catalog rows, and `GEOGRAPHY`/`TABLE-SHELLS` are not tables.
- `fact.acs_bulk_estimate` untouched; no retirement.
- **Loop memory:** next is Story 10.5 (district metric registry), then 10.6; no new sources before 10.6.

**Operator direction and dataset universe (2026-12-18).**
- Operator goal: ingest everything we responsibly can into one normalized research database that anyone can stand up and fill themselves (download -> inventory -> ingest from original endpoints into their own `DATA_ROOT`), plus research tools others build reports on. Operator picked the district chain first (Story 10.3 onward); this lifts the "Epic 10 paused" note for the chain only. Contracts, capacity previews and approval before any multi-GB download still apply.
- `research-db datasets` (board) and `research-db datasets --universe` (everything known: 65 roadmap rows, 30 registered-only datasets, 22 documented candidates in `inventory/candidate-datasets.yaml`, 4 policy exclusions). A test fails if a roadmap or `sources.yaml` dataset is missing from the universe, so nothing is forgotten. Candidates list what is still unverified; they authorize nothing.
- Story 10.3 verified already shipped (PR #132): 7,272 division-boundary links (441/444 cd119; the 3 unlinked are Census `ZZ` undefined areas in CT, IL, NH; sldu/sldl 6 each likewise) and 766,797 relationship crosswalk rows (`weight_type=none`). BEF rows are not loaded (roadmap stays `planned`). Roadmap rows `census.tiger.cd/sldu/sldl` and `census.redistricting_relationship` corrected to `loaded`; `stories.yaml` 10.3 -> done, 10.4 -> ready.
- Finding: `inventory/sources.yaml` still registers a `markets` provider (prices, indices) although policy forbids market-price data; the universe lists it as excluded. Not removed yet.
- **Loop memory:** next is Story 10.4 (packed 2024 ACS congressional-district facts from the 568 retained 2024 tables), then 10.5, 10.6; no new sources before 10.6.

**Full-year 2024 hearings and CourtListener pilot loaded (2026-12-18).**
- `research-db load-govinfo-hearings --year 2024 --full-year`: 934 hearings (909 new, 25 updated from the pilot), 0 without text, 26,249 roster entries all resolved by BioGuide. Contract `govhearings` notes the operator approval; rerun adds nothing. `mart_hearing_roster` / `mart_person_evidence`: 11/11 dbt tests pass.
- CourtListener (`courtlistener.cases`, roadmap `partial`): `research-db load-courtlistener --court scotus --year 2024 --limit N` (token from `COURTLISTENER_API_KEY`, never logged). Pilot: 60 Supreme Court opinion clusters (2024-01-05..01-08; the feed has several entries per day), rerun 0 inserted / 60 updated. Context-only: judges and panels stay raw strings, citations as printed, no person/org/bill joins (no `person_join` block declared). New `mart_court_cases`, 9/9 dbt tests.
- Telemetry (PR #202) captured both loads: file log `logs/opendiscourse.jsonl`, `research-db run-report`. Gap: events logged before `IngestionRun` starts (e.g. sitemap/package fetches) reach the file but not `ingest.run_event`.
- CI note: `tests/test_fec_summary.py` was flaky (zip stamped with the clock); fixed with a fixed timestamp.
- **Open:** other courts/years beyond the 500-cluster cap, Congressional Record backfill (~1.9 GB/yr), stuck `openstates.dump` run 3984e2ab and its "could not determine data type of parameter $2" failure.
- **Loop memory:** 8A-8D, bill backfill, FTS index, telemetry, full-year hearings and CourtListener pilot done; 8C-3 broader CourtListener scope awaits operator.

**Telemetry and run reporting added (2026-12-18).**
- New `telemetry.py` (JSON-lines log, secret redaction, HTTP timing), table `ingest.run_event` (migration `c5a1e7d93b48`), `IngestionRun` emits run_started/finished/failed, `research-db run-report`. See `docs/telemetry.md`.
- First report showed one run stuck in `running` since 2026-12-17 (`openstates.dump`, run 3984e2ab) and one failure ("could not determine data type of parameter $2", `openstates.dump`, 2026-12-18 01:11). Neither is fixed here.
- Migration-head pins in three test files updated to `c5a1e7d93b48`.

**Bill-clause full-text index added (2026-12-18).**
- Migration `b3e8d1f46a27`: GIN index `core.document_chunk_text_fts_idx` on `to_tsvector('english', text)` (201 MB, built live in ~8 min; schema only). A "rural broadband" search over 943k chunks now takes ~3 ms via the index. Queries must use the same `to_tsvector('english', text)` expression.
- `render_baseline_ddl.py --check` clean; `just check-fast` 866 passed; DB test `test_fulltext_index_exists` passes.

**Bill-text backfill done (2026-12-18).**
- `research-db chunk-bills` over every loaded Congress: 133,280 documents chunked this run (the rest were already done by the pilot), 923,213 chunks written, 0 failures. Totals now 943,322 chunks over 137,544 bill documents. Local files only, nothing downloaded; no retained files touched.
- `mart_bill_clauses` rebuilt; 6/6 dbt tests pass. A GIN full-text index migration is still deferred.
- **Loop memory:** 8A-8D done, 8B backfill done; 8C-3 blocked on operator CourtListener token.

**Phase 8D (read-only export surface) done (2026-12-18); v8 loop complete except the CourtListener token gate.**
- `research-db export` now covers six allowlisted mart relations (`person_evidence`, `organization_evidence`, `bill_clauses`, `hearing_roster`, `floor_speeches`, `record_bill_references`) with reviewed `--where column=value` filters, `--id namespace:value` (official identifiers only; names rejected) and `--limit` (default 100,000, max 1,000,000). Large relations need a filter or limit; a result bigger than the limit raises instead of truncating; outputs are never overwritten. Bound parameters only, no SQL accepted.
- Added `docs/citizen-checkout.md` (download -> inventory -> ingest -> mart -> export on a clean machine).
- **Still open for the operator:** CourtListener API token (`courtlistener.cases` planned), full-year hearings (~150 MB), Congressional Record backfill (~1.9 GB/year), and the 137,506-bill chunk backfill (~1.3 GB).
- **Loop memory:** 8A, 8B (pilot), 8C-1, 8C-2, 8D done; 8C-3 blocked on operator token.

**Phase 8C-2 (GovInfo Congressional Record pilot) live on port 5434 (2026-12-18); CourtListener still gated.**
- Probed: a daily issue zip (`/content/pkg/CREC-YYYY-MM-DD.zip`, zero-auth) is ~9.5 MB and holds per-granule HTML/PDF plus `mods.xml`; the MODS marks speakers by official BioGuide id (`congMember@bioGuideId`, role SPEAKING) and prints bill references (congress, type, number). `bulkdata/CREC` is 404.
- Added `govinfo.congressional_record` (inventory source `govinfo_record`, approved contract `govrecord`, field checklist, roadmap `partial`), `providers/govinfo_record.py`, 10-stage `ingestion/govinfo_record.py`, `research-db load-govinfo-record --year 2024 --limit 2` (hard cap 5 issues, ~50 MB). Issue zips retained byte for byte in `DATA_ROOT` (SHA-256). Live pilot: **2 issues, 61 granules, 16 with BioGuide speakers (all resolved), 37 bill references (all matched to `core.bill` by congress+type+number)**; rerun inserted 0 / updated 61. `person_join` for this dataset is `ready` via `bioguide`.
- New marts: `mart.mart_floor_speeches`, `mart.mart_record_bill_references`, and a `floor_speech` domain in `mart.mart_person_evidence`; 15/15 dbt tests passed.
- **Operator gates:** whole-year CREC is ~1.9 GB of zips (needs your OK); CourtListener `search` needs a free API token (still not supplied, so `courtlistener.cases` stays `planned`); speech text is not yet chunked (retained in the zip only).
- **Loop memory:** 8A, 8B (pilot), 8C-1, 8C-2 done; 8C-3 CourtListener blocked on the token. Next unfinished: 8D (read-only export over the marts).

**Phase 8C-1 (GovInfo committee hearings pilot) live on port 5434 (2026-12-18); Congressional Record and CourtListener still open.**
- Probed (2026-12-18): `govinfo.gov/bulkdata/CHRG` and `/CREC` return **404** (the earlier roadmap route did not exist); `api.govinfo.gov` needs a free key; **zero-auth works** via the per-year sitemap (`/sitemap/CHRG_{year}_sitemap.xml`, 933 hearings in 2024), `/metadata/pkg/{id}/mods.xml`, and `/content/pkg/{id}/html/{id}.htm`. CourtListener `search` returns **401** without a token; only `courts` listing is anonymous.
- Added `govinfo.hearings` (inventory source `govinfo_hearings`, approved contract `govhearings`, field checklist, roadmap `partial`), `providers/govinfo_hearings.py`, 10-stage `ingestion/govinfo_hearings.py`, and `research-db load-govinfo-hearings --year 2024 --limit 25`. Raw MODS + text kept verbatim in a deterministic zip in `DATA_ROOT` (SHA-256). Live pilot: **25** hearings, **606** roster members (all resolved by BioGuide id; 17 hearings carry rosters), 0 without text; rerun inserted 0 / updated 25 on the same artifact. `person_join` for `govinfo.hearings` is `ready` via `bioguide` (GovInfo supplies the ids; witnesses stay raw strings, roster means "listed on the record", not attendance).
- New marts: `mart.mart_hearing_roster` (per hearing x roster member) and a `hearing_roster` domain in `mart.mart_person_evidence`; 17 / 17 dbt tests passed.
- **Operator gates:** (1) CourtListener needs a free API token (`courtlistener.cases` stays `planned` until you supply one; never commit it). (2) A full-year hearings backfill is ~900 hearings, ~150 MB/year, and needs your OK. (3) Congressional Record daily issues are ~9.5 MB zips (~1.9 GB/year): only a 1-2 day pilot next, bigger needs approval.
- **Loop memory:** 8A, 8B (pilot), 8C-1 done. Next unfinished: 8C-2 (Congressional Record bounded pilot), then 8D.

**Phase 8B (bill-clause chunker + `mart.mart_bill_clauses`) built; pilot loaded on port 5434 (2026-12-18). Full backfill awaits operator OK.**
- `research-db chunk-bills [--congress N] [--limit N] [--rebuild]` (`ingestion/bill_chunks.py`, SQL in `repositories/bill_chunks.py`) reads each `govinfo_bill_text` member from its retained, checksum-validated zip (via `ingest.current_artifact`), requires the member bytes to equal the document's recorded SHA-256 (a refreshed zip is reported as stale, never chunked), and writes deterministic clause-first chunks to `core.document_chunk`: one chunk per section when it fits 1,200 words, else lead text plus sub-units, sentence-split only at leaves (150-word overlap), tiny neighbours merged within a section (floor 150). Metadata carries structural `path`, `section_number`, `heading`, `xml_id`, `xml_xpath`, `char_start/char_end`, bill identity, and source artifact id + SHA-256. Identical text gets a position-salted checksum (`duplicate_text: true`) so no chunk is dropped. No migration; no entity tags written.
- Pilot: **4,300** bill-text documents (Congress 116 and 119) -> **20,109** chunks (avg 261 words, max 1,200, 32 MB text, 41 MB table), 0 failures. Tests: 8 unit + 4 DB, `dbt test` 6/6 on `mart.mart_bill_clauses`.
- **Operator gate:** full backfill of all **137,506** documents is estimated at ~1.3 GB of table data (~45-60 min) from local retained zips, no network. A GIN full-text index (separate adoption-safe migration, roughly doubling that size) is deferred until after the backfill. Run: `research-db chunk-bills`.
- **Loop memory:** 8A, 8B (pilot) done. Next unfinished: 8C (Congressional Record, hearings, CourtListener contracts + pilots), then 8D.

**Phase 8A (entity evidence marts + `entity-profile`) complete on port 5434 (2026-12-18).**
- Built `mart.mart_person_evidence` (domains: `vote` 47.17M, `bill_sponsorship` 7.81M, `committee_seat` 3,898, `campaign_finance` 2,861) and `mart.mart_organization_evidence` (`nonprofit_filing` 500, `federal_award` 200, `lobbying_registrant` 100, `lobbying_client` 100) as views keyed by identifier-resolved IDs, with `source_artifact_id`, `canonical_url` (null when the source has none, never invented), `reliability_tier`, and `metric_version`. 12 / 12 dbt tests passed (needs `DBT_ALLOW_EXPERIMENTAL_ADAPTERS=true`; `accepted_values` uses the `arguments:` form for dbt-fusion).
- Added read-only `research-db entity-profile --person bioguide:ID|fec:ID` / `--org ein:ID|uei:ID|senate_lda_registrant:ID|senate_lda_client:ID` (`entity_profile.py`): unknown identifiers return `unresolved` (exit 1), names are rejected (exit 2), and `coverage_notes` list unloaded domains (court cases, floor speeches, hearing witnesses; House disclosures have no BioGuide bridge so are not attached to people). Live: Schumer by BioGuide resolves in ~4 s.
- **Loop memory:** 8A done. Next unfinished: 8B (BILLS XML clause chunker), then 8C, 8D.

**Phase 7A (Senate LDA federal lobbying), 7B (IRS Form 990 nonprofits/NGOs), 7C (USAspending federal awards), and 7D (entity graph & bill-clause blueprint + future dataset registration) complete on port 5434 (2026-12-18, PRs #189–#192).**
- **Phase 7A — Senate LDA Federal Lobbying Connector (PR #189):** Registered `senate_lda` / `senate.lda_lobbying` in `inventory/sources.yaml` with field checklist `inventory/fields/senate.lda_lobbying.yaml`; added zero-auth `providers/senate_lda.py` and 10-stage Connector `ingestion/senate_lda.py` (`research-db load-senate-lda --year 2025 --limit 200`); built `mart.mart_lobbying_filings`. Live pilot loaded **100** 2025 filings and **162** canonical registrant/client organizations with **0** duplicates on rerun; **7 / 7** dbt tests passed.
- **Phase 7B — IRS Form 990 Nonprofits / NGOs Connector (PR #190):** Registered `irs_990` / `irs.form_990_nonprofits` in `inventory/sources.yaml` with field checklist `inventory/fields/irs.form_990_nonprofits.yaml`; added streaming zero-auth `providers/irs_990.py` (bounded slices of the official IRS TEOS CSV index) and 10-stage Connector `ingestion/irs_990.py` (`research-db load-irs-990 --year 2025 --limit 500`), retaining raw CSV in `DATA_ROOT` and resolving nonprofits strictly by 9-digit **EIN** into `core.organization` + `core.organization_identifier (namespace='ein')` plus filings in `core.document` (`document_type='irs_form_990'`). Built `mart.mart_nonprofit_organizations` (EIN-keyed NGO registry with filing counts and form types). Live pilot loaded **500** NGOs / **500** filings (**88** 990PF filings) with **0** new inserts on rerun; **7 / 7** dbt tests passed. NGO officers are never name-matched to `core.person`.
- **Phase 7C — USAspending.gov Federal Awards Connector (PR #191):** Added zero-auth `providers/usaspending.py` (bounded fiscal-year search of contracts and grants plus per-award detail for place-of-performance Congressional district) and 10-stage Connector `ingestion/usaspending.py` (`research-db load-usaspending --fiscal-year 2025 --limit 200`), retaining the raw JSON bundle in `DATA_ROOT` with SHA-256 and resolving recipients strictly by official 12-character **UEI** into `core.organization` + `core.organization_identifier (namespace='uei')` plus awards in `core.document` (`document_type='usaspending_award'`). Built `mart.mart_federal_awards_by_district` joined to `core.geography` Congressional districts (unmatched source districts kept with null geography). Live pilot loaded **200** awards (**100** contracts, **100** grants), **127** recipient organizations, **122** with a source district and **121** matched to a district geography; rerun inserted **0** rows and created **0** organizations; **7 / 7** dbt tests passed. Recipients are never name-matched to `core.person`.
- **Phase 7D — Entity Graph, Bill Clauses & Research Portal Blueprint (PR #192):** Registered `courtlistener.cases`, `govinfo.congressional_record`, and `govinfo.hearings` on `inventory/dataset-roadmap.yaml` (status `planned`, `verified: false`, `person_join` gate where person-keyed). Wrote `docs/research/2026-12-18-entity-graph-and-bill-clauses.md` specifying the unified `core.person`/`core.organization` evidence marts with primary-source links and no name matching, a deterministic GovInfo BILLS XML clause chunker into `core.document_chunk` with deterministic vs exploratory entity tagging, and the portable `download -> inventory -> ingest -> dbt mart -> read-only API/export` contract. No schema migration required.

**Phase 6A (13/13 OpenStates tables live), 6B (monthly `refresh-openstates` + systemd partial fix), and 6C (portability audit + NGO/lobbying roadmap) complete on port 5434 (2026-12-18, PRs #184–#186).**
- **Phase 6A — 13 / 13 OpenStates Tables Complete (PR #184):** Extended `ingestion/openstates_promote.py` to promote the remaining 3 OpenStates tables (`opencivicdata_division` → `core.division`, `opencivicdata_post` → `core.post`, `opencivicdata_billdocument` → `core.document` + `core.bill_document` via Postgres `COPY` temp tables) and added `--auxiliary-only` fast nationwide backfill. Backfilled all 56 / 56 U.S. jurisdictions live in **4m28s**: **+293** divisions, **+7,634** legislative posts, and **+901,585** official state bill documents/fiscal notes.
- **Phase 6B — Monthly OpenStates Refresh Workflow & Overnight `bill_text` Diagnosis (PR #185):** Verified the first scheduled `od-refresh-congress.timer` run (Dec 17 05:15 UTC) completed all 8 steps (`legislators`, `committees`, `billstatus`, `house_votes`, `senate_votes`, `link_bills`, `classify_votes` all `succeeded`; `bill_text` loaded `19,207` versions and exited `2` for `partial`). Added `SuccessExitStatus=2` to `scripts/ops/od-refresh-congress.service` (and reloaded installed user unit) so non-fatal partial runs succeed while exit code 1 still alerts on real failures. Built portable `ingestion/refresh_openstates.py` (`research-db refresh-openstates --dry-run/--month/--snapshot-key/--limit/--skip`) and disabled opt-in monthly systemd templates (`scripts/ops/od-refresh-openstates.{service,timer}` — awaiting operator approval of the ~4–8 GB/month `.pgdump` budget).
- **Phase 6C — Portability Audit & Next-Wave Roadmap (PR #186):** Verified `scripts/render_baseline_ddl.py --check` and all inventory/progress/contract/person-join validators pass with `0` errors. Confirmed zero hardcoded machine paths in any active portable Connector (only two legacy constants remain in `legvalidate.py:21` and `fec_bulk.py:143`). Registered **IRS Form 990 (`irs.form_990_nonprofits`, NGOs by EIN)** and **Senate LDA (`senate.lda_lobbying`, federal lobbying)** alongside existing `usaspending.awards` on `inventory/dataset-roadmap.yaml`.

**56 / 56 U.S. states, territories, and DC + multi-cycle FEC (2018–2026) + multi-year House disclosures (2020–2025) + unified overview marts live on port 5434 (2026-12-17, PRs #179–#182).**
- **56 / 56 Nationwide State Promotion Complete (0 person conflicts, 100% roll-call parity):** Upgraded `ingestion/openstates_promote.py` to Postgres `COPY` temp tables + set-based `INSERT ... SELECT ... ON CONFLICT DO NOTHING` (PR #181) and promoted all remaining 30 U.S. states/territories (`OR`, `WA`, `AZ`, `IA`, `LA`, `SC`, `MT`, `MI`, `MO`, `PR`, `WV`, `FL`, `RI`, `CT`, `PA`, `MD`, `MS`, `GA`, `VA`, `OK`, `TN`, `TX`, `HI`, `MN`, `NC`, `NJ`, `MA`, `CA`, `NY`, `IL`). All **56 / 56** U.S. states, territories, and Washington D.C. are now live in `core`/`fact` (**63** total jurisdictions in `core.jurisdiction`).
- **Multi-Cycle FEC Campaign Finance (2018–2026):** Loaded 4 additional FEC election cycles (`2018`, `2020`, `2022`, `2026`) alongside `2024` via `load-fec-summary` (~1.5 MB/cycle straight from `fec.gov`). Rebuilt & tested `mart.mart_member_campaign_finance`: **2,861** rows across **925** BioGuide-linked Congressional members across **5** cycles (**\$12.91B** total receipts).
- **Multi-Year House Clerk Financial Disclosures (2020–2025):** Loaded 5 additional years (`2020`–`2024`) alongside `2025` via `load-house-fd` (~100 KB/year, zero auth, never name-matched). Verified `mart.mart_house_disclosure_filings`: **16,060** official filings across **6** years (**3,463** STOCK Act Periodic Transaction Reports).
- **Unified Overview Marts (PR #180):** Added and tested `mart.mart_member_overview` (**12,798** federal politicians combining career Congressional votes, sponsored/enacted laws, committees, executive terms, and 2018–2026 FEC fundraising — zero opaque scores or verdict labels) and `mart.mart_bill_overview` (cross-layer federal/state/local bill & summary view).
- **Nationwide State & Governor Marts Rebuilt & Tested (12/12 dbt tests):**
  - `mart.mart_state_member_voting_profile`: **60,620** voting profiles across **12,440** state legislators in **51** states/DC.
  - `mart.mart_governor_bill_actions`: **415,676** Governor executive bill actions across **225,674** bills in **53** states/territories/DC.
- **Verified live warehouse scale (port 5434, `pg_class.reltuples` + exact mart counts, 1.3 TB free on `odspace`):** `core.jurisdiction` = **63** (**56/56** U.S. states/territories/DC), `core.person` ≈ **31,707**, `core.bill` ≈ **1.69M**, `core.bill_action` ≈ **14.14M**, `core.bill_sponsorship` ≈ **8.72M**, `core.roll_call` ≈ **1.22M**, `fact.member_vote` ≈ **47.21M**.

**Phase 5A (FEC), 5B (House Clerk FD), 5C (26/56 states live), and 5D (District Context) complete and live on port 5434 (2026-12-17, PRs #176–#177).**
- **Phase 5A — FEC Campaign Finance (PR #176):** Approved `fecsummary` contract in `inventory/contracts/fecbulk.yaml` and opened `fec.campaign_finance` `person_join` strictly via `core.person_identifier (namespace='fec')`. Built portable HTTP client (`providers/fec.py`) and 10-stage Connector (`ingestion/fec_summary.py`, `research-db load-fec-summary --cycle 2024`) downloading `cn`, `cm`, `ccl`, and `webl` (~1.45 MB total/cycle) directly from `fec.gov` into `DATA_ROOT` + `stage.fec_row`. Live 2024 load: **41,730** rows staged (`cn`: 9,796; `cm`: 20,937; `ccl`: 8,619; `webl`: 2,378; rerun inserted `0`). Built & tested `mart.mart_member_campaign_finance` (6/6 dbt tests): **565** rows across **557** BioGuide-linked Congressional members (**\$2.684B** receipts, **\$458.09M** PAC contributions, `reliability_tier='established'`, zero verdict labels). Itemized multi-GB `indiv`/`pas2` remain disabled pending separate approval.
- **Phase 5B — STOCK Act / House Clerk Financial Disclosures Trial (PR #177):** Built zero-auth `providers/house_fd.py` and 10-stage Connector `ingestion/house_fd.py` (`research-db load-house-fd --year 2025`) retaining `2025FD.zip` (~107 KB) in `DATA_ROOT` and loading **2,977** official 2025 filings (**515** STOCK Act Periodic Transaction Reports, 930 Candidate, 431 Annual, 134 Amendments; rerun inserted `0`) into `core.document` (`document_type='house_financial_disclosure'`). Kept `disclosures.financial` `person_join = blocked` (never name-matched). Built & tested timeline-only `mart.mart_house_disclosure_filings` (**2,977** rows, 8/8 dbt tests).
- **Phase 5C — Second 10-State OpenStates Batch Live (`ne`, `nm`, `nh`, `oh`, `me`, `wi`, `in`, `al`, `dc`, `ky`):** Promoted 10 more jurisdictions via `research-db promote-openstates --all-states --skip-existing --limit 10` (19m40s, **0** person conflicts, **100%** roll-call parity on every state under the new `ocd-vote` key): **+120,585** bills, **+975,938** bill actions, **+509,130** sponsorships, **+70,497** roll calls, **+3,449,387** member votes, **+4,241** legislators. **26 / 56** U.S. states/territories/DC are now live (30 remaining). Rebuilt & tested state/Governor marts (12/12 dbt tests): `mart.mart_state_member_voting_profile` = **23,071** rows (**4,853** legislators across **22** states/DC); `mart.mart_governor_bill_actions` = **97,724** actions across **59,391** bills in **23** jurisdictions.
- **Phase 5D — Cross-Domain District Context Mart (PR #177):** Built & tested `mart.mart_district_legislative_context` (8/8 dbt tests) bridging legislative districts (`congressional_district`, `sldu`, `sldl`) via `core.geography_crosswalk` to county-level Census ACS measurements in `mart.mart_geography_year_measurement`: **13,860** rows across **126** districts and **110** metrics (`reliability_tier='exploratory'` where Census relationship files carry `weight_type='none'`).
- **Verified live warehouse totals (port 5434):** `core.jurisdiction` = **33**, `core.person` = **20,866**, `core.bill` = **393,059**, `core.bill_action` = **3,087,704**, `core.bill_sponsorship` = **3,488,731**, `core.roll_call` = **217,196**, `fact.member_vote` = **14,413,278**, `stage.fec_row` = **41,730**, `core.document (house_fd)` = **2,977**.

**Daily Congress refresh timer enabled (2 GB/day approved) + 10-state OpenStates batch live (2026-12-16).**
- **R6 / R9 daily Congress refresh timer live:** Operator approved the **2 GB/day** unattended download limit. Installed and enabled `~/.config/systemd/user/od-refresh-congress.{service,timer}` (`05:15 UTC` daily, `Persistent=true`, `RandomizedDelaySec=15m`, using `/home/cbwinslow/.local/bin/uv`), verified active via `systemctl --user list-timers` and `research-db refresh-congress --dry-run`.
- **10-state OpenStates batch live (`wy`, `nd`, `sd`, `nv`, `id`, `co`, `ks`, `vt`, `ut`, `ar`):** Promoted **10** more U.S. states via `research-db promote-openstates --all-states --skip-existing --limit 10` (23m41s, **0** person conflicts): **+67,925** bills, **+911,638** bill actions, **+320,682** sponsorships, **+81,964** roll calls, **+3,004,076** member votes, and **+3,508** state legislators. **16 / 56** U.S. states/territories are now promoted (40 remaining).
- **Utah `roll_call` key collision fixed & re-promoted (2026-12-16, PR #174):** Audited all 12 promoted states with roll calls; only Utah (`ut`) had duplicate non-unique `v["identifier"]` labels collapsing vote events. Updated `openstates_promote.py` to always key `core.roll_call.external_id` on OpenStates' globally unique `v["id"]` (`ocd-vote/...`) and preserve `v["identifier"]` in `metadata`. **Wiped 2,431 collapsed derived `core.roll_call` rows and 112,645 derived `fact.member_vote` rows for `jurisdiction = 'ut'`** (retained artifacts untouched), normalized Vermont's `780` 1-to-1 `external_id` values to `ocd_id`, and re-promoted Utah live: **30,367 / 30,367** Utah roll calls (**+27,936**) and **474,332** Utah member votes (**+361,687**) loaded with `0` conflicts. Rebuilt `mart.mart_state_member_voting_profile` (**11,109** rows, **2,286** state legislators, 6/6 dbt tests passed). Updated live totals: `core.roll_call` = **146,699**, `fact.member_vote` = **10,963,891**.
- **Refreshed dbt marts (live, 12/12 tests passed):** `mart.mart_state_member_voting_profile` = **11,274** rows (**2,286** state legislators across **12** states); `mart.mart_governor_bill_actions` = **59,063** Governor actions across **33,296** bills in **13** jurisdictions.
- **Verified live warehouse totals (port 5434):** `core.jurisdiction` = **23**, `core.person` = **16,625**, `core.bill` = **272,474**, `core.bill_action` = **2,111,766**, `core.bill_sponsorship` = **2,979,601**, `core.roll_call` = **118,763**, `fact.member_vote` = **10,602,204**.

**Phases 3B, 3C, 4B, and 4C complete and live on port 5434 (2026-12-16, PRs #169–#171).**
All three layers of U.S. government (Federal Congress + Presidents/VPs, State/Territory Legislatures + Governors, and Local/Municipal) are now live, normalized, and provenance-backed in `opendiscourse`:

- **Phase 3B (PR #169 — OpenStates bill actions, sponsorships & batch mode):** Extended `ingestion/openstates_promote.py` and `research-db promote-openstates` to promote `opencivicdata_billaction` → `core.bill_action` (preserving Governor signings, vetoes, and overrides) and `opencivicdata_billsponsorship` → `core.bill_sponsorship` (OCD `person_id` only; unlinked person and committee sponsorships preserved with `person_id = NULL`, never name-guessed). Optimized FDW reads from multi-way foreign-table joins to chunked `= ANY(%s)` indexed lookups (~16× faster: Delaware dropped from ~11m to 42s) and added resumable `--all-states` / repeatable `--jurisdiction` / `--limit` / `--skip-existing` batch mode targeting the 56 U.S. states, territories, and DC. Live-verified on **Delaware** (`28,940` bill actions, `59,016` sponsorships, 0-change rerun) plus **5 additional U.S. jurisdictions** (`AK`, `VI`, `GU`, `AS`, `MP` — adding Alaska's `3,822` bills, `91,519` bill actions, `12,074` sponsorships, `4,825` roll calls, `12,862` member votes, `172` legislators, 0 conflicts).
- **Phase 4C (PR #170 — `B001005` shared-ID fix & executive mart):** Diagnosed the `B001005` `multiple_owners` conflict: upstream `executive.yaml` assigns `icpsr_prez: 99883` to **both** James Buchanan (`B001005`) and John Breckinridge (`B000789`). Updated `ingestion/executives.py:parse_executives()` to drop identifiers shared across >1 executive before person resolution while preserving the full unmodified upstream JSON in `core.legislator_source_record`. Deleted the bogus shared `('icpsr_prez', '99883')` row and re-ran `research-db load-executives` live: **80 / 80** U.S. Presidents & Vice Presidents (**131** terms) loaded with **0 conflicts**.
- **Phase 3C + 4C dbt marts (PR #170):** Built and tested 3 new marts live (`dbt run` 3/3, `dbt test` 18/18 passed):
  - `mart.mart_state_member_voting_profile`: **367** rows across **164** state legislators in DE and AK.
  - `mart.mart_governor_bill_actions`: **3,846** Governor executive bill actions (`signed`, `vetoed`, `sent_to_governor`, `became_law`) across **2,979** bills in AK, DE, and VI.
  - `mart.mart_executive_terms`: **131** Presidential/VP terms across **80** executives linked by `person_id`/BioGuide to Congressional voting and sponsorship history.
- **Phase 4B (PR #171 — Zero-auth local government pilot):** Registered `nyc_open_data` / `local.nyc_council` (NYC Open Data Socrata `6ctv-n46c`, 11,622 bills & local laws, zero auth, public domain) with 13-field completeness checklist (`inventory/fields/local.nyc_council.yaml`), HTTP adapter `providers/nyc_open_data.py`, and 10-stage Connector `ingestion/local_nyc_council.py` (`research-db load-local-nyc`). Live pilot loaded **200** recent NYC Council bills (**121** enacted local laws, **4** sessions; rerun inserted `0` new rows).
- **Verified live warehouse totals (port 5434):** `core.jurisdiction` = **13**, `core.person` = **13,117**, `core.membership` = **45,667**, `core.bill` = **204,549** (`us`: 194,367; `de`: 5,467; `ak`: 3,822; `gu`: 480; `vi`: 213; `ny_nyc`: 200), `core.bill_action` = **1,200,128**, `core.bill_sponsorship` = **2,658,919**, `core.roll_call` = **36,799**, `fact.member_vote` = **7,598,128**.
- **Operator-gated / next items:**
  1. Approve the unattended daily download byte limit (recommended: 2 GB/day) to enable `od-refresh-congress.timer` (R6/R9).
  2. Congress 120 starts 2027-01-03 (R8).
  3. Promote the remaining 50 states/territories from `openstates_source` whenever ready (`research-db promote-openstates --all-states --skip-existing --limit N`).
  4. Begin Phase 5 cross-domain joins (Census/ACS/AHS housing, FRED, FEC campaign finance, STOCK Act disclosures, FBI crime) under `person_join` contracts.

**Phase 3 OpenStates single-state promotion pilot (Delaware) live on port 5434 (2026-12-16).**
Built drift-gated, identifier-only state promotion pipeline (`ingestion/openstates_promote.py`,
`research-db promote-openstates --jurisdiction <ocd_id>`). Guarded by `check_openstates_fdw_drift(conn)`
(133/133 FDW columns), never writes to `openstates`, never name-matches people. Live Delaware pilot (`ocd-jurisdiction/country:us/state:de/government`, snapshot `data-2026-07`): **14**
sessions, **48** organizations, **142** state legislators (0 conflicts), **5,467** state bills, **8,561**
state roll calls, and **190,910** individual member votes promoted into `core`/`fact` (**97.65%** linked by
OCD ID; `4,591` OpenStates rows with `voter_id IS NULL` counted as `unresolved_person_votes`, never
name-guessed). Second run on `main` was 100% idempotent (0 created/upserted). Also verified live that Granicus
Legistar (`webapi.legistar.com/v1/seattle/bodies`) returns HTTP 403 without an API token; recorded in
`docs/research/2026-12-16-all-layers-source-contracts.md`.

**Phase 4A Federal Executives (`congress.executives`) live on port 5434 (2026-12-16).**
Added portable `ExecutivesConnector` (`ingestion/executives.py`, `research-db load-executives`) downloading
`unitedstates/congress-legislators` `executive.yaml` at pinned commit `7b6dfafc` into `DATA_ROOT` (29.8 KB).
Live load results: **79 / 80** U.S. Presidents and Vice Presidents loaded (`52` matched to existing Congressional
records by BioGuide/GovTrack, `27` created, `130` presidential/VP terms in `core.membership`, `79` lossless
safety copies in `core.legislator_source_record`, `95` identifiers attached). One upstream identifier conflict
(`B001005`, `multiple_owners`) was safely refused and recorded in `ingest.identity_conflict` (exit 2, partial);
rerun was 100% idempotent (0 created/changed). Verified with `just check-fast` (798 passed) and
`tests/test_executives_load.py` (3 passed).
**OpenStates 133-column FDW drift gate live & Goal-Seek Prompt v2 ready (2026-12-16).**
Audited all 13 `openstates_source` FDW tables (**133 / 133** columns) into `inventory/fields/openstates.dump.yaml`
and added a fail-closed read-only drift gate (`ingestion/openstates_audit.py`, Story #100 CAP-2): verified live
on port 5434 (`passed: true`, 0 unmapped tables, 0 unmapped columns). Updated `docs/GOAL-SEEK-PROMPT.md` to v2
(Phases 3–5: 119th refresh/Congress 120, Federal Executives `executive.yaml`, OpenStates state promotion
`#101`–`#102`, Governors & Local Legistar pilot, and Cross-Domain joins).

**Phase 2 legislative & committee marts live, Dependabot #32 fixed, and all-layers source contracts drafted (2026-12-16).**
Upgraded `semver` (`3.0.4 -> 3.2.1`) to close high-severity Dependabot alert #32. Completed Phase 2 dbt profile
marts on live port 5434 (`dbt run` 2/2 succeeded, `dbt test` 8/8 passed): `mart.mart_member_legislative_profile`
(**7,713** member × Congress rows across **1,572** members; 194,340 sponsored bills, 4,276 enacted laws) and
`mart.mart_member_current_committees` (**3,919** current seats across **533** members and **228** committees,
explicitly tagged `current_only`). Macro integrity check on live DB confirmed **0** NULL `person_id` across
2,585,873 sponsorships, 3,919 committee seats, and 2,068 social accounts; **0** NULL `vote_kind`; **0** stuck
`running` runs. Drafted portable all-layers source contracts (federal executives, OpenStates state promotion,
governors, and local Legistar/CDP) in `docs/research/2026-12-16-all-layers-source-contracts.md`.

**Phase 2 federal voting profile marts live + R6/R11/R24/R3/R2 shipped (2026-12-16).**
Built and tested `mart.mart_member_voting_profile` (table) and `mart.mart_member_vote_history` (view) in dbt
on live port 5434 (`dbt run` 4/4 succeeded, `dbt test` 5/5 passed): **6,608** member × Congress × chamber
profiles across **1,451** distinct members (Congresses 108–119, 556 profiles in the 119th) with versioned
`v1` attendance, party agreement, split-party agreement, vote-kind counts, and full drill-down to official
roll calls and bills. Also merged **PR #158 (R2)**, **PR #159 (R3)**, **PR #161 (R24)**, **PR #162 (R6
`refresh-congress` + systemd templates)**, and ran **R11** (`expire-stale-runs`) live (7 dead `running` rows
marked failed, 0 remaining). Next operator gates: approve unattended download byte limit for R6 timer and
approve Congress 120 (starts 2027-01-03) for R8; next build phase: Phase 3 OpenStates promotion (Issues #100–#102)
and Phase 4 Governor/Legistar source contracts.

**R24 social-account handle history live (2026-12-16).**
Applied Alembic revision `a9c4e2b81f30` (`core.person_social_account_history`), backfilled all 2,068 current
social accounts into history (`active_history = 2,068`), registered on `PERSON_REFERENCES`, wired upsert +
non-destructive retirement on rename/drop, and changed unlisted social networks to preserve the full safety
copy and mark the run `partial` instead of aborting the whole member load. Verified with `just check-fast`
(789 passed) and `tests/test_legislators_load.py` (37 passed).

**R3 `vote_kind` live across all 23,413 roll calls (2026-12-16).**
Applied Alembic revision `f1b7d3e9a204` (`core.roll_call.vote_kind` + `vote_kind_version`, CHECK constraint)
and ran `research-db classify-votes` on live port 5434 (`version = v1`): 7,808 passage, 6,942 amendment,
6,736 procedural, 1,721 nomination, 31 election, 14 treaty, 161 other (99.3% classified; rerun updated 0).
Wired into House and Senate parsers/upserts. Verified with `just check-fast` (788 passed) and House + Senate
DB connector tests (105 passed).

**R2 Senate amendment bill links live, completeness audit, and goal-seek loop (2026-12-16).**
Audited all federal legislative field checklists (`inventory/fields/congress.*.yaml`): zero silent truncation
(every source retains its raw file plus a lossless JSON safety copy in `core.*_source_record`). Confirmed
architecture: keep `opendiscourse` (`core`/`fact`) as the single master database and promote OpenStates state
data from read-only `openstates_source` FDW rather than inserting federal data into OpenStates (ADR-0002).
Live R2 finding: **2,988** Senate amendment roll calls (initially estimated at 603) named a loaded parent bill
in `amendment_to_document_number` (14 others named `Treaty Doc.` and stay unlinked). Updated
`senate_vote_parse.py` and `sql/query/votes/link_senate_roll_call_bills.sql` (using a CTE hash-join key),
ran `research-db link-vote-bills` on live port 5434 (**2,988** new Senate bill links; total Senate linked rose
from 2,046 to **5,034**, total linked roll calls **19,696**; rerun linked 0). Added **R24** to
`_bmad-output/specs/spec-voting-first-redesign/SPEC.md` (preserve social-account handle history and retired
accounts; treat newly added unlisted social networks as partial runs) and drafted `docs/GOAL-SEEK-PROMPT.md`
for `/goal` review-and-test loops. Open next: R3 (`vote_kind`), R24, R11 (7 stuck runs), R6/R9 (portable
`refresh-congress` + 119th refresh), R8 (Congress 120 starts 2027-01-03).

**Refresh inputs fixed and members reloaded (2026-11-27, second session).** Merged #150-#153. `load-legislators`
and `sync-committee-membership` now download the publisher's latest commit (R7, R22). Live port 5434 is at revision
`e5a3f9c1b846` (eight more social networks). Both loads ran from `unitedstates/congress-legislators` commit
`2b1fe728` (2026-11-22). **Wiped 42 derived `core.membership` rows** (dataset `congress.legislators`, 42 members,
terms starting 1989-2001): each was an older start date of a term the files still list, overlapping the corrected row.
All 42 are listed in `ingest.run.parameters.superseded_terms` on run `1ba39ce1-e41a-44c4-a741-6035cd949723`; retained
files were not touched (R23, fixed in #153). Verified after the load: 12,770 people, 45,536 terms with 0 overlapping
pairs, 2,068 social accounts, 1,306 district offices, 559 committees, 3,919 committee seats, 7,394,356 member votes
(unchanged). A backup finished 13:56 UTC the same day, before these loads.
Open: R6 (one refresh command and timer; needs a size preview and an operator-approved limit); an unlisted social
network still stops the whole member load (decision wanted: keep failing, or keep the safety copy and mark the run
partial, which is recommended); seven `ingest.run` rows are stuck at "running" (six `congress.congress_gov_bills`
from 2026-09-26, one `census.acs_housing_archive` from 2026-10-01; R11); bills and bill text not refreshed.

**Voting repair, first session (2026-11-27). Resume from `docs/SESSION-HANDOFF-2026-11-27-VOTING-REPAIR.md`.**
Merged #145, #146, #147, #149. Live on port 5434: revision `c7e2b94d5a13`; 14,662 House and 2,046 Senate roll calls
linked to bills; votes refreshed (House to 2026-11-19, Senate to 2026-11-20; 15,198 + 8,215 roll calls, 7,394,356
member votes, every roll call has an official source file). **Wiped 62 derived `fact.member_vote` rows**
(`openstates.legislation`/`federal-votes-119`, BioGuide G000606, membership starts 2025-11-12). Tally comparison: 2
roll calls disagree (was 64). Backup and restore drill passed with the second copy. The Clerk moved its files to
`/evslegacy/`. Bills and bill text were not refreshed, and no data refresh is scheduled. This lifts the
"nothing changed" note in the entry below.

**Priority change (operator, 2026-11-27).** The operator chose to reorder work around three goals, voting first:
(1) link House roll calls to bills, refresh federal data and automate the refresh; (2) federal politician voting
profiles; (3) campaign finance; (4) disclosures and trades, small trial first; (5) bill explanations; state data after.
This lifts the 2026-10-10 sequencing rule that money and disclosure work wait for Story 10.6; Epic 10 is paused, not
dropped. The identity gate (`person_join`), source contracts and capacity previews still apply. `AGENTS.md` and
`epics.md` still state the old order and need updating. The design review is closed: the operator approved keeping
the project and repairing it (2026-11-27; `_bmad-output/specs/spec-voting-first-redesign/`). Read-only findings the same day: 0 of 15,185 House roll calls have `bill_id` (14,651 of 15,148 with a
legislative number match a loaded bill); `fact.member_vote` has no index leading on `person_id` (one member's history
took 4.4 s; 0.14 s on an indexed temporary copy). Nothing in the warehouse was changed.

**Story 10.3 status (2026-10-10, live run done for the relationship files; branch `story-10-3-division-boundary-crosswalk`, PR pending).**
Migration `a1d4c8e6f372` applied to the live warehouse. Relationship files (24 files, 123 MB) downloaded, staged, loaded and validated
(`ok: true` for all 24): 766,797 rows in `core.geography_crosswalk`; rows with a blank side in the Census file (area not in the
other geography) are counted per file as `blank_side` and not stored. Block equivalency files (BEF, 74 MB, about 15 GB database) are NOT downloaded; they need a separate go.
Division links (final, verified 2026-10-10): every non-placeholder boundary has exactly one division link: 441 congressional, 4,873 state house, 1,958 state senate
(7,272 of 7,287; the other 15 are Census `ZZ` water/no-district placeholders). Every linked division id exists in the OpenStates snapshot (0 missing).
The 196 divisions without a link are all old congressional districts (e.g. New York's former 27th) that belong to earlier Congresses.
**OpenStates link expanded (operator go, 2026-10-10):** `GRANT SELECT` on `opencivicdata_division` (193,807 rows) and `opencivicdata_post` (7,657) to `openstates_fdw`
in database `openstates`, then `IMPORT FOREIGN SCHEMA` of those two into `openstates_source` (read-only). Cause of the gap: the original allow-list covered only bills, votes and people.
**Why codes did not match, and the three rules now in force:**
1. Same code, different spelling (Alaska senate `00A`, MD/MN/ND/SD house `01A` vs OCD `sldu:a`, `sldl:1a`): code rule in `seed_sld_divisions.sql`/`link_divisions.sql`, five states only; 202 divisions.
2. No shared code (MA House and Senate, NH House, VT House and Senate, DC wards, PR): Census names the district, OCD writes a slug of that name. The reviewed file
   `inventory/geography/ocd-sld-crosswalk-2024.csv` (545 pairs) is produced by `scripts/build_ocd_sld_crosswalk.py`, which refuses to write unless every id is in the pinned official OCD list
   (`opencivicdata/ocd-division-ids` commit `1ec1eda0`, checksums pinned), no two districts share an id, and the id is an OpenStates division. Two accepted exceptions carry written evidence
   (VT `50ORC` Orange-Caledonia: OCD says ended 2023-01-03 but OpenStates holds a seat; VT `50WWB`: OpenStates keeps the seat on `windham-bennington-windsor`). The linker reads the file by identifier only.
3. The earlier numeric seeding was wrong for MA/NH House, DC and PR (those ids exist nowhere in OpenStates; DC and PR also used the wrong OCD form). **Wiped 380 derived seeded divisions and their links**
   (MA House 160, NH House 164, DC 8, PR 48; `core.division` rows with `metadata.seeded_from = census.tiger`, no posts); no artifact files were touched. Replaced by the reviewed pairs.
Known and left as is: 46 New Hampshire House and 44 Vermont House OpenStates divisions hold seats but have no 2024 Census district (old floterial/sub-districts); report only.
Open items: (1) Census publishes no district-to-PUMA file; the PUMA bridge is a later weighted crosswalk (BEF + block-to-PUMA + block population). (2) BEF files not downloaded; need a separate go.
(3) Deleted the untracked `story-10-2-tiger-validation.json` (numbers are recorded above).

**Product direction set (2026-10-10).** The operator approved
`_bmad-output/planning-artifacts/briefs/brief-OpenDiscourse-2026-10-10/` (vision brief and addendum):
a free local political research center that produces published findings and politician report cards,
with eight tracks (1 votes, 2 bill text, 5 outcomes by place, 8 report cards are core). The data audit is
`docs/data-audit-2026-10-10.md`. Decision: keep all ACS PUMS (all years, 1- and 5-year) as typed tables with
weights and replicate weights; nothing is dropped until the typed load reconciles. Story 10.3 is specified in
`_bmad-output/implementation-artifacts/spec-10-3-division-boundary-crosswalk.md` (draft, awaiting go).
Postgres query tracking and tuning are approved and need a restart at a quiet moment. No project rules
(`AGENTS.md`) have been changed yet.

**District programme approved; Story 10.2 live validation in progress (2026-10-05).**
The operator approved `_bmad-output/specs/spec-district-linked-context/`.
`stories.yaml` is the executable Epic 10 queue and
`inventory/geography-vintages.yaml` is the verified Census geography calendar.
First proof remains deliberately narrow: 119th-Congress member term → official
119th TIGER boundary → retained 2024 ACS 5-year district facts → reviewed metric
registry → `mart.congressional_district_period`. Completing Story 10.6 opens
`slice_proven`; until then no horizontal source expansion or national block/tract
download.

Story 10.2 implementation is merged: PR #122 / `95fd1dc0` added the official
2024 TIGER CD119 + SLDU/SLDL package, publisher-directory discovery, resumable
checksum-retained acquisition, PostGIS promotion, field guards, validity, and
source/stage/load reconciliation. PR #124 / `f52a04ab` added
`research-db ingest tiger-bulk-validate --plan <plan>` plus `--rerun-load`
for evidence-led warehouse validation and idempotency proof. PR #126 /
`64d80b81` froze the independently verified publisher completeness baseline:
56 CD119 + 52 SLDU + 50 SLDL ZIPs = 158 artifacts. Discovery still reads the
official Census indexes, but the 2024 package now fails closed if any layer's
member count differs from that reviewed manifest. CI passed the fast lane,
deterministic/PostGIS suite, pre-commit, CommitCheck, and qlty for all three
Story 10.2 PRs.

**Story 10.2 live validation complete; Story 10.3 unblocked (2026-10-05).**
The full live warehouse acquisition, staging, PostGIS load, and validation sequence
ran against the live cluster for all 158 artifacts (56 CD119 + 52 SLDU + 50 SLDL ZIPs;
252,067,867 retained bytes). All per-layer counts reconciled perfectly:
- `cd119`: 444 source features == 444 staged == 444 loaded boundaries (0 validity mismatches)
- `sldu`: 1,964 source features == 1,964 staged == 1,964 loaded boundaries (0 validity mismatches)
- `sldl`: 4,879 source features == 4,879 staged == 4,879 loaded boundaries (0 validity mismatches)
Total loaded: 7,287 district boundaries. Full validator reported `passed: true`.
Idempotency proof (`--rerun-load`) reported `attempted: true`, `stable: true` (0 changes,
clean re-promotion). Smoke comparison of Alabama CD119 against `pygris` confirmed exact
GEOID match across all 7 districts with centroid coordinates identical to 15 decimal places.
Story 10.2 is complete; issue #117 closed; Story 10.3 (issue #118) is unblocked.
ADR-0006 remains the storage contract at `docs/adr/0006-district-period-and-packed-acs.md`.

**ACS loader stopped; district-linked plan drafted (2026-10-05).** The operator
stopped the ACS PUMS/AHS staging service after 153.3 M rows (1,731 members, 0
rejected; `stage.acs_pums_record` 286 GB, JSONB). Nothing deleted. The database is on
the 1.4 TB-free workspace volume, not the root disk. Decision: keep person-level
microdata but store it as ~55 typed columns (231 B/row measured), and store ACS table
facts packed (9.3 B/fact measured vs ~375). Next: the draft
`_bmad-output/specs/spec-district-linked-context/SPEC.md`, starting with district-level
ACS from already-retained files. See
`docs/SESSION-HANDOFF-2026-10-05-ACS-STOP-AND-DISTRICT-PLAN.md`. Do not restart
`od-acs-housing-archive.service`.

**OpenStates monthly snapshot (2026-10-05).** The refresh design is
`docs/openstates-snapshot-refresh.md`. Contact fields, including Twitter,
email, phone, office, and links, are retained and are not person-join keys.
BioGuide remains the only person join. `bootstrap openstates-dump` checks the
official `YYYY-MM` address and downloads again when the publisher's ETag,
modification time, or size changes. The old file stays. October 2026 is the
snapshot being acquired. The download does not restore into the database
named `openstates`. Issue #100 and draft PR #107 stay a read-only audit.
The July audit's missing restore proof stays unresolved history.

**Database tests (2026-10-03).** One PostGIS server is used for a test run.
Migrations run once into a template database, and each test module gets a
private copy (`tests/db_cluster.py`). Do not start a container per test file.
Parallel database tests stay off until each worker has its own template.
Proof: `tests/test_db_cluster.py` and `tests/test_run_ledger.py` passed
together in one run (13 tests, one server start). The full database suite
was not rerun.

**Census plan command (2026-10-03).** A Census housing plan with a complete
publisher size, or with no files listed, no longer opens the warehouse
database. The warehouse is opened only to fill a publisher row that has no
size, using an already-saved file of the same address and checksum. A known
publisher size is left as published even when a saved copy has a different
size.

**OpenStates Story 1 stopping point (2026-10-02).** At the operator's request,
audit work is paused and saved on `feat/openstates-audit-story-1` at `7363339`,
not merged into main. Resume in `/home/cbwinslow/workspace/opendiscourse-story-1`
and read that branch's `docs/SESSION-HANDOFF-2026-10-02-OPENSTATES-STORY-1.md`.
The snapshot inventory and scoped reference evidence are saved; post-review
focused checks passed 19 unit and eight database tests. Story #100 is still open
pending parent-derived coverage, fresh consistent/tagged evidence, actual restore
lineage and mapping approval. No source, schema, FDW or identity-link writes were
performed. Preserve the unrelated Congress/FEC working-tree changes here.

Last updated: 2026-10-01. Congress 106 bills match Congress.gov (10,840).
Congress 107 is still short two bills whose detail pages return HTTP 500.
Member profiles are loaded on port 5434. See "Session handoff (2026-09-27)".
The done-state for bills, votes, and members remains
`_bmad-output/specs/spec-opendiscourse/legislative-north-star.md` (SPEC CAP-10).
Read this first when resuming, then `AGENTS.md`,
`_bmad-output/specs/spec-opendiscourse/SPEC.md`, and
`_bmad-output/planning-artifacts/epics.md`. If this file and code disagree, the
code and tests win (hierarchy of truth in `AGENTS.md`). Update this file when a
decision or story status changes.

For the current ACS archive staging run and the approved dataset-inventory
work, read `docs/SESSION-HANDOFF-2026-09-29-ACS-STAGING-AND-INVENTORY.md`.
The prior `docs/SESSION-HANDOFF-2026-09-28-ACS-RECOVERY.md` retains the
Census rejection and fallback investigation.

**FEC workflow selected (2026-10-01).** The next data-source effort is a
reproducible FEC campaign-finance workflow, before congressional investment
disclosures. It begins with a small official 2023–2024 candidate/committee,
candidate-to-committee-linkage, and `pas2` transaction pilot, then expands to
all approved available 2000–2024 FEC source families only after the pilot,
typed-model, per-batch capacity, reconciliation, and identity gates pass.
Existing FEC files on an operator-specific path are not a project input or
rebuild proof. FEC people links remain blocked until a reviewed
candidate/committee identifier bridge opens the BioGuide-based gate; never join
names. The FEC plan and upstream-project review are in
`docs/SESSION-HANDOFF-2026-10-01-FEC-WORKFLOW.md` and
`_bmad-output/specs/spec-fec-reproducible-ingest/`.

**FEC/OpenStates programme approved (2026-10-02).** The operator approved the
phased 2000–2024 FEC and OpenStates promotion programme in
`_bmad-output/planning-artifacts/sprint-change-proposal-2026-10-02.md`.
OpenStates remains the full read-only source snapshot, to be promoted into
owned, provenance-linked research tables rather than copied as its Django
schema. FEC requires compact typed, cycle-partitioned facts, retained official
ZIP evidence, and an identifier-only bridge to politicians. The existing
four-file FEC pilot is a reproducibility gate, not the final coverage target.
No bulk transfer, schema migration, or person-join enablement is approved by
this planning decision alone.

**OpenStates political-core specification queued (2026-10-02).** The first
strict-gated programme story now has its own contract at
`_bmad-output/specs/spec-openstates-political-core/`. It requires a complete
field-disposition inventory, source fingerprint/drift gate, explicit coverage
reporting, identifier-only person links, reconciliation, and a bounded pilot
before any broad OpenStates promotion. The current read-only snapshot is
evidence, not proof of complete historical coverage; no source database writes,
schema migration, or bulk promotion have started.

**Political research-mart specification queued (2026-10-02).** The researcher
interface contract is at `_bmad-output/specs/spec-political-research-marts/`.
It defines the initial political profile, office-term, member-vote, bill,
candidate-cycle-finance, and district-year marts, including grain, coverage
states, evidence drill-through, and historical-geography safeguards. These are
planned views, not evidence that their dependent source coverage is complete.
The planning-readiness record and exact queue/implementation boundary are in
`_bmad-output/planning-artifacts/political-research-programme-readiness-2026-10-02.md`.

**Independent planning review incorporated (2026-10-02).** The programme
contracts now require a complete restored-snapshot versus FDW relation inventory,
not just FDW-visible fields; every FEC family × cycle must receive a documented
resolution; a publisher-unavailable product is a coverage finding rather than a
zero or failure; FEC committees never bridge directly to people; and political
mart grains are unambiguous. The review resulted in contract tightening only;
it did not authorize source writes, transfer, promotion, migration, or joins.
The planning-session handoff is
`docs/SESSION-HANDOFF-2026-10-02-POLITICAL-RESEARCH-PLANNING.md`.

**Political-research GitHub workflow (2026-10-02).** The programme is tracked
by parent issue [#99](https://github.com/cbwinslow/opendiscourse/issues/99)
and six real GitHub sub-issues: [#100](https://github.com/cbwinslow/opendiscourse/issues/100)
(strictly read-only OpenStates audit), [#101](https://github.com/cbwinslow/opendiscourse/issues/101)
(schema), [#102](https://github.com/cbwinslow/opendiscourse/issues/102)
(OpenStates promotion), [#103](https://github.com/cbwinslow/opendiscourse/issues/103)
(FEC 2000–2024), [#104](https://github.com/cbwinslow/opendiscourse/issues/104)
(verified identity bridge), and [#105](https://github.com/cbwinslow/opendiscourse/issues/105)
(research marts). Only #100 is active; the remaining stories are explicitly
blocked by their stated prerequisites. Keep the issue checklist synchronized
with the committed specs; use a focused pull request to close each story.

**FEC pilot implementation (2026-10-01).** The disabled four-file Connector
now builds a fail-closed official manifest for `cn24.zip`, `cm24.zip`,
`ccl24.zip`, and `pas224.zip`, then requires explicit transfer approval before
it retains or stages anything. Its stage rows remain source-shaped and linked
to immutable evidence; bridge reporting counts unresolved FEC candidate IDs
but creates no person link. No FEC transfer has been approved or started.

**Congress 120 readiness (2026-10-01).** Congress 120 is now an explicitly
selectable future target, while ordinary coverage, bill-text, and vote commands
remain limited by default to Congresses 108–119. The browser catalogue shows a
disabled `congress120wip` record that cannot acquire anything: it first needs
an official GovInfo manifest, a capacity preview, and separate operator
approval of the exact bounded run. This is code readiness only; it did not
download, stage, publish, or schedule Congress 120 data. Census's 2026
congressional-boundary data remains a separate WIP decision: the existing
TIGER loader supports 2016–2025 shapefile packages and does not model
congressional districts.

**ACS retained-size preflight repair (2026-10-01).** A fresh preflight stopped
with zero rows before transfer because Census omitted the size for the official
2013 one-year `csv_hsd.zip`, even though the exact Census object had already
been retained with a checksum. The bounded repair allows only a current usable
artifact with the same deterministic key and original URL, a checksum, a
positive recorded size, and a matching regular local file to supply that
missing size. It does not change publisher-size discovery, fallback behavior,
the capacity gate, or the final download-size check. The repair is approved for
the next managed preflight; no restart has been observed or claimed here.

**Staging restart approved (2026-10-01).** The managed ACS/AHS staging load
stopped on 2026-09-30 when PostgreSQL was restarted by an administrator. The
source archive remains intact: all 3,762 usable official artifacts are still
retained (136,873,504,564 bytes), and no rows had been published. The database
restart also left no usable `ingest.run` checkpoint for the interrupted load,
so its 29,819,604 derived `stage.acs_pums_record` rows could not safely be
continued. After the operator explicitly approved recovery, only
`stage.acs_pums_record` and the empty `stage.ahs_record` were truncated;
`core.housing_archive_release` remained empty and raw artifacts were not
changed. `just check-fast` passed (644 tests) before the fresh managed,
ledger-backed staging pass was started. Do not start another copy; inspect its
unit status, journal, and `research-db source-status census.acs_housing_archive`
instead.

## Reliable ACS/AHS source recovery (2026-09-28)

The housing-archive connector now retries a temporary Census ZIP failure before
considering a verified equivalent Census URL. It refuses an alternate unless it
is a Census HTTPS URL with the expected published byte count and a non-HTML
response. The fallback context and retained bytes keep the logical publisher
object identity while recording the URL actually used and its checksum. No
archive transfer was started or completed by this change.

`research-db source-status census.acs_housing_archive` is the read-only report
for the approved selection and gaps, retained usable bytes, failures, staged
rows, and published rows. After reviewing a freshly generated capacity manifest
and explicitly approving transfer, the safe resume command is:

```sh
uv run python -m opendiscourse_research.ingestion.acs_archive \
  --all-official-indexes --approve-transfer
```

This command remains subject to the existing capacity gate and does not replace
the required operator approval of the current manifest.

**Approved retry stopped safely (2026-09-28, 20:16–20:28 UTC).** One managed
`od-acs-housing-archive.service` regenerated its manifest, reused the 2,277
usable artifacts, and retried the one failed ZIP. Census again returned a
247-byte HTML rejection page for the primary URL. The separately published
official backup returned a 5,157,739-byte ZIP, but the discovery code had
mistakenly treated the primary HTML page's byte count as the expected ZIP size
and therefore refused the backup. No bad bytes were retained; staging and
publishing remain at zero. The repair keeps the original logical URL, rejects
HTML-family size probes, and uses only that documented Census ZIP backup to
establish a verified expected size. Run no second copy while the repair is
being verified. Check factual state with the read-only
`research-db source-status census.acs_housing_archive` report.

**Recovery retry running (2026-09-28, 20:46 UTC).** After the ZIP-response
repair was verified, the operator-approved single managed
`od-acs-housing-archive.service` was started again from commit `806e2da`. It
is regenerating the official manifest before it transfers any missing bytes;
it reuses the 2,277 usable artifacts and must not be run a second time.

**Recovery retry stopped safely (2026-09-28, 20:49 UTC).** Census returned a
247-byte HTML rejection page for another selected file, 2019 five-year PUMS
`csv_hut.zip`, so its size was correctly treated as unknown and the capacity
gate refused the archive before transfer. There is no separately published,
verified official Census alternate for that file. The retained artifact count,
bytes, staging, and published-row counts remain unchanged. Wait for the
original Census URL to serve a binary ZIP; do not substitute another provider
or start a second copy.

**Recovery resumed (2026-09-29, 08:58 UTC).** The previously blocked 2019
five-year PUMS ZIP again reports an official binary response and a size of
7,590,713 bytes after its rejection cache expired. The operator-approved
single `od-acs-housing-archive.service` was restarted from `main`; it first
rebuilds the official manifest and capacity-gates it, then reuses retained
artifacts and acquires only missing bytes. Do not start another copy.

**Raw archive complete; staging repair and restart (2026-09-29).** The managed
recovery acquired all **3,762** selected official artifacts (**136,873,504,564
bytes**) with zero transfer failures. It then stopped before committing any
stage rows because official 2005 PUMS ZIPs use the older `ss05p...` and
`ss05h...` CSV member names, which the loader did not recognize. Commit
`23e56c7` recognizes the bounded legacy `ss` + two-digit-year + person/housing
marker family, retains fail-closed behavior for malformed names, and passed
`just check-fast` (638 tests). The single service restarted at 10:52 UTC from
that commit. It reuses every retained artifact; do not run a second copy.

**ACS/AHS schema and ingestion audit (2026-09-29).** The active managed run
has no current service error signal; raw source records are retained and the
live warehouse check found no invalid indexes, unvalidated constraints,
duplicate ACS stage keys, or missing current-artifact checksums. The audit
also found work that must be completed before the archive is called
production-ready: a full run ledger, per-member reconciliation, official
dictionary/field-definition import, AHS end-to-end coverage, projection
geography/type guards, and a batch/COPY performance path. Do not modify or
restart the active service to make these changes. Full findings and the
sequenced repair plan are in
`docs/research/2026-09-29-acs-schema-and-ingestion-audit.md`.
**ACS run ledger and reconciliation complete (2026-09-29).** The archive
Connector now records a durable run, per-artifact/member reconciliation,
completed-member checkpoint, and terminal result. It refuses publication when
a selected member is unreconciled, and the read-only status report separates
the latest run from historical artifact failures. Verification passed: 641
fast tests and 387 database tests. The active managed archive service remains
untouched. Deferred follow-ups are a user-facing resume command, explicit
duplicate/non-CSV ZIP member policy, and row-level rejection accounting; see
`_bmad-output/implementation-artifacts/deferred-work.md`.

## Longitudinal coverage decision (2026-09-27)

The operator wants the widest practical official annual history for every
source, targeting calendar year 2000 where the publisher offers an equivalent
product. The source-completion queue now records that target without treating
a later publisher start as an accidental omission. Each source still needs its
own availability audit, capacity check, and build spec before acquisition.

For ACS, standard 1-year releases are available from 2005 through 2024 except
for 2020, when Census issued no standard 1-year estimates. Standard 5-year
periods begin with 2005-2009 and run through 2020-2024. Keep the products
separate: a year-over-year change compares adjacent available 1-year values;
a five-year change compares two non-overlapping 5-year periods five years
apart (for example, 2015-2019 versus 2020-2024). Never average five annual
values into a 5-year ACS estimate or fill a missing ACS year with a different
Census product. The decision record is
`_bmad-output/specs/spec-longitudinal-source-coverage/`.

The existing 2021-2024 5-year comprehensive-delta job is deliberately
separate and unchanged. Its 2022 plan is recorded loaded; confirm its health
result before beginning the 2023 plan. Do not overlap that job with the new
PUMS/AHS archive transfer.

**Housing microdata archive implementation (2026-09-27).** The repeatable
`census.acs_housing_archive` Connector is implemented but no archive transfer
has been started. It discovers every standard ACS PUMS 1-year release
(2005–2024 except 2020), every 2005–2009 through 2020–2024 PUMS 5-year
release, and every published 2001–2023 AHS release directory, retaining the
full raw CSV source records and source dictionaries/notes. It selects only the
newest relational AHS PUF for a national or metropolitan sample to prevent
duplicate observations. The completed 2026-09-27 official preflight selected
3,762 artifacts: 136,860,756,606 download bytes and 586,386,830,521 peak
required bytes, against 2,134,320,922,624 bytes free. It found no unknown
sizes and records only the stated publisher gaps. The user must explicitly
approve transfer before bytes are acquired. Verification: `just check-fast`
615 passed; `just check-db` 384 passed. The separate 2021–2024 ACS 5-year
detailed-table load remains independent and must finish its health check before
any later release is begun.
The detailed resume instructions are
`docs/SESSION-HANDOFF-2026-09-27-ACS-HOUSING.md`.

## Session handoff (2026-09-27)

The download is still stopped. Do not start `sync-congress-bills` again for
a full 106–107 pass. A list-page comparison against Congress.gov on
2026-09-27 (88 list pages, no bill-detail calls) found four bills in the
publisher list and not in `core.bill`. Nothing in the database is extra.

| Congress | Congress.gov list | `core.bill` | Missing |
|---|---:|---:|---|
| 106 | 10,840 | 10,838 | `hconres` 321, `hjres` 65 |
| 107 | 10,791 | 10,789 | `hr` 2842, `hr` 2843 |

The 107 pair is the two detail pages that returned HTTP 500. Their other
six files are on disk and marked loaded; the detail file is absent, so a
later run will try those two pages again. The 106 pair was not in
`failed_parts`: all seven files for each are on disk and marked loaded, and
there is still no `core.bill` row. A normal rerun will skip them. That is
the hole already written down (file marked loaded, row not saved, restart
skips the bill). The cosponsor-only failures are still 106 S 1378, 106
SRES 218, and 107 HR 5346; those three bills are in `core.bill`, and those
three cosponsor files are not marked loaded, so a later run will try them
again. Live totals the same morning: 194,363 bills, 12,770 people, 23,359
roll calls, 7,384,589 member votes, 135,136 bill-text versions.

**Gap fill (same day).** `research-db sync-congress-bills` was run again
after a skip fix: a bill is skipped only when every file is loaded and the
`core.bill` row exists. It saved 5 bills from files already on disk, skipped
21,624, and did not save 2. Congress 106 is now 10,840, matching the
Congress.gov list. The two saved from disk are 106 `hconres` 321 and 106
`hjres` 65. Congress 107 is still 10,789. H.R. 2842 and H.R. 2843 still have
no detail page (HTTP 500). The three cosponsor pages still return HTTP 500:
106 S 1378, 106 SRES 218, and 107 HR 5346. Do not start another full pass
until Congress.gov answers those five pages.

**Member profiles are loaded.** From a second checkout of `main` at
`e3ca6eb`, `research-db init-db` moved port 5434 from `e8c2a9d14b59` to
`c9e4a1b27d83`, then `research-db load-legislators` finished exit 0.
People stayed 12,770. Birthday is stored for 12,228. Gender is stored for
all 12,770. Leadership rows 156, social accounts 1,731, district offices
1,306, safety copies 14,594. Unknown BioGuide ids: none. The first attempt
stopped because Gary Palmer (`P000609`) is listed twice as House Republican
Policy Committee Chair starting 2021-01-03, with end dates 2023-01-03 and
2025-01-03. The typed row keeps the later end. Both entries stay in his
safety copy. That one-line SQL change is in the second checkout and is not
on `main` yet. Do not switch this folder onto `main`.

**Tracker reconciliation (same day).** A read-only check on port 5434 confirms 10,840
bills in Congress 106, 10,789 in 107, 23,359 official roll calls, 7,384,589 member
votes, 12,770 people, and 45,535 memberships. `inventory/progress.yaml` now marks the
official House and Senate vote sources and the legislator profile source as loaded. The
reproducible profile run is `2acfd000-8f44-4eb4-94d3-6baee9566801`; it succeeded with the
Gary Palmer duplicate-leadership rule and retains the later 2025-01-03 end date. The five
Congress.gov HTTP 500 pages remain the reason the 106-107 bill source is ready rather than
loaded. Person-merge committee-seat verification remains separate work.

**Person-merge committee-seat verification (same day).** Read-only live check of
the reviewed Marlin Stutzman merge passed: the duplicate person is gone, and all four
committee seats point to the surviving person, retain BioGuide `S001188`, and resolve
to that person's BioGuide identifier. The merge audit predates the committee load, so
its historical move count is zero; the current linked-seat result and the database
regression test prove the later load preserved the merged identity.

**Congress.gov recovery path (same day).** `research-db recover-congress-bills` now
retries only the five named publisher failures; it never scans the 106–107 bill list.
If H.R. 2842 or H.R. 2843 still lacks detail, it can be saved as a partial bill from
the retained official list row, with each available child fact linked to its own
evidence. The command ran on port 5434: it saved both partial bills, with their own
list evidence records and no sponsorship rows. The three unavailable cosponsor pages
remain named retry failures and never create inferred people.

**Congress 107 retry (2026-09-28).** A bounded retry of only H.R. 2842 and
H.R. 2843 detail endpoints again received HTTP 500 from Congress.gov. Both
list-backed partial bills remain saved; no detail, sponsorship, or person facts
were invented. Do not run the full bill downloader; retry these named pages only
after the publisher recovers.

## Session handoff (2026-09-26, evening)

Stop here. The download is finished and the service is stopped. This folder
is still branch `docs/download-congress` at `7b673c4`. Its remote is gone.
`main` is ahead of this folder: `e3ca6eb`, pull request #94. Do the next
work from a second folder checked out from `main`.

**The bill download finished.** `od-congress-bills.service` exited at
20:26 UTC on 2026-09-26 with status 2. The JSON in
`/tmp/congress-bills-106-107.log` says `bills` 14,290, `skipped` 7,339,
`partial` true, `not_saved` 2, and 5 `failed_parts`. Status 2 means those
pages were recorded and the rest was saved. It does not mean the service
is still running.

The five pages Congress.gov still answered with HTTP 500:

- 106 S 1378 cosponsors
- 106 SRES 218 cosponsors (BioGuide `C000269`, the page that stopped the earlier run)
- 107 HR 2842 detail (not saved)
- 107 HR 2843 detail (not saved)
- 107 HR 5346 cosponsors

**Saved (port 5434, morning of 2026-09-27):** Congress 106 has 10,838 bills
in `core.bill`. Congress 107 has 10,789. Together that is 21,627, which is
the run's 14,290 plus 7,339 skipped, minus the 2 bills whose main page was
not saved.

**Member load is merged and not applied.** Pull request #94 is on `main` as
`e3ca6eb`. `research-db load-legislators` on that commit also saves birthday,
gender, leadership, the Washington office on each term, current social
accounts, district offices, and a safety copy of each file entry. Middle
name, suffix, nickname, and earlier last names are name facts and do not
change the shown name. The live database on port 5434 has not been migrated
and has not been loaded. Check out `main` in a second folder, run
`research-db init-db` there, then `research-db load-legislators`. Do not
switch this folder onto `main` first; leave it as the record of the run.

**Field list.** `inventory/fields/congress.legislators.yaml` is on `main`
(pull request #93, `aee4efa`). Presidents stay in `executive.yaml`. A social
account or district office that leaves a later file is removed. An unknown
BioGuide is kept and reported.

**After this:** compare the 10,838 and 10,789 counts with Congress.gov's
own list totals, and decide what to do about the 2 unsaved bills and the
3 saved bills whose cosponsor page was a server error. Then apply the
member load from a `main` checkout, as above. Do not redo Voteview, the
budget-office columns, committee seats, or the 108–119 loads. Do not start
`sync-congress-bills` again until that comparison is written down. A rerun
would retry only the parts that are not fully loaded.

## Session handoff (2026-09-26, afternoon)

Stop here. The download is running. Do not start a second copy.

**Why about eight hours, down from about three days:** Congresses 106 and 107
are about 21,600 bills, and each bill is about seven requests, so the job is
about 150,000 requests. The server allows 20,000 an hour, and 150,000 divided
by 20,000 is about eight hours. That is the floor. The old client waited 0.8
seconds on its own and only made about 2,200 requests an hour, which was about
three days. A 10-second count of gate turns on 2026-09-26 was 52, about 18,700
an hour, against the live header of 20,000.

**Running again.** `research-db sync-congress-bills` for Congresses 106 and 107
started at 15:03 UTC on 2026-09-26 as the user service `od-congress-bills.service`
(main process 3115412, Python 3115462). Quitting this session does not stop it.
Stopping that service does. Log `/tmp/congress-bills-106-107.log`. The command
holds a database lock. Do not start a second copy.

The earlier copy ended at 07:28 UTC on HTTP 500 for the cosponsors of Senate
resolution 218 in Congress 106. At 14:33 UTC that page still returned HTTP 500,
while the bill's own page returned HTTP 200. Congress.gov's error says a member
term is missing for BioGuide `C000269`. The loader now records an HTTP 5xx on
one part, saves the bill when the main page is in hand, and continues. A missing
key, a refused page, or a dropped connection still stops the run. A finished run
with any such part exits 2 and prints `failed_parts`. Exit 0 means every part
was saved. Bills already saved were kept. No file had been saved for 106 SRES 218
before this rerun.

**Saved so far at the 15:03 restart (port 5434):** Congress 106 had 7,336
bills in `core.bill` and 7,340 detail files on disk. Congress 107 had 1
bill in `core.bill`. See the evening handoff for the later counts.
The folder `congress/congress_gov` has 51,415 files whose names start with
`106` and 51 whose names start with `107` (mostly the 107 bill list). No
file was saved for 106 SRES 218.

**Congress.gov speed is in the code.** `src/opendiscourse_research/rate_gate.py`
is the shared turnstile. `providers/congress_api.py` and
`providers/congress_bills.py` use it for this download and the older one-bill
commands. It follows `X-RateLimit-Limit` (20,000 on this key, not the README's
5,000), spaces requests across the rolling hour, and slows down on a 429 or an
empty remaining count. Several bills download at once.

**GovInfo is not on that turnstile.** `providers/govinfo.py` still waits a
fixed 1.0 second between requests (`PACE_SECONDS`). It does not read a live
rate-limit header. Same pattern for the fixed pauses in the clerk, Senate, and
vote downloaders. Next code task: put GovInfo, then those other downloaders,
on the shared turnstile using each site's own limit.

**Resume:** if process 3115412 is gone before the log shows a finished JSON
count, run `uv run research-db sync-congress-bills` from this branch (or from
`main` after this change is merged). It skips a bill whose every part is
already loaded, and it tries a part that was only recorded as a server error.
Do not start that command while this service is running.

**Merged.** Pull request #85 is on `main` as `eb99a62`. Pull request #86,
the committee-seat tests, is on `main` as `2ce035c`. Pull request #87
recorded that merge. The progress-list id is `conggovbills`. The loader's
source id stays `congress.congress_gov_bills`. Pull request #88 still said
the download was running; do not merge that text. Dependabot pull requests
#11, #12, #14, and #31 stay open on purpose. `wip/lake-registry-homelab`
stays on this machine and is not shipped.

**Known limits, fix after this download, not during it:**
- If the job is killed in the short moment after a bill's file is marked
  loaded and before the database row is saved, a restart skips that bill
  even though it is not in the database. The long downloading part does
  not have this hole.
- A bill part longer than 40 pages would be saved short, with no error.
  A real bill is not expected to be that long.
- A page link is followed even if it leaves Congress.gov, and the API key
  would go with it. The official pages stay on Congress.gov.
- The run note always says Congresses 106–107, even if someone asks for
  other years. This run is those years.
- Subject names from this download may not use the same id spelling as
  the GovInfo bills. Compare them after the load, before joining subjects.

**Already done, do not redo:** Voteview relink is merged (#84). Budget-office
columns are live. Official bills, votes, and members for Congresses 108–119
are loaded. This download is only the 2000–2002 gap. Qodo skills were removed
from `~/.claude/skills` and should stay removed. Push this branch after commits.

**After the download:** compare `core.bill` counts for 106 and 107 with
Congress.gov's list totals, then apply the member load from `main`
(`e3ca6eb`). The field list is already written.

## Session handoff (2026-09-25)

Stop here if you are about to start a new source. The legislative north star
is written. Do not start a second database. Do not open Epic 7.

**Decision:** Success for this workflow is CAP-10, spelled out in
`_bmad-output/specs/spec-opendiscourse/legislative-north-star.md`. The same
bar is Epic 9's goal, PRD success metric SM-4, and the coverage target in
`v1-scope.md`. A command on `main` is not "loaded".

**Live check (port 5434, after the 2026-09-26 Voteview relink):** people
12,770, bills 172,736, official roll calls 23,359, committees 559, committee
assignments 3,895, CBO estimates 17,640, Voteview members 51,064 (50,803
linked), Voteview roll calls 113,553 (23,303 linked to an official vote),
Voteview parties 848. The relink stored 284 new ICPSR numbers.

**Live apply (2026-09-25, after #79 merged as `e176eca`):** `research-db init-db`
moved port 5434 from `c4e8a1b93d27` to `e8c2a9d14b59`. That created the empty
Voteview tables and filled `core.bill_cbo_cost_estimate` from bills already
stored: **17,640** estimates on **11,426** bills. Every row has a publication
date, title, and link. **17,617** have a description (23 source items omit it).
People, bills, and official roll calls were unchanged (12,770 / 172,736 /
23,359). Voteview rows were still 0 at the moment the migration finished.

**Voteview load (2026-09-25, exit 2, "needs a look"):** `research-db sync-voteview`
loaded 51,064 member rows, 113,553 roll calls, and 848 party rows. It did not
download `HSall_votes.csv`. BioGuide disagreements: 0. Presidents left unlinked
on purpose: 129. House and Senate rows with no person: 655, of which **546**
are in Congresses 108–119 (294 people). All 546 carry a BioGuide that already
belongs to a person; none of those Voteview ICPSR numbers are stored on that
person, and the loader links only on an ICPSR it already has. Example: Tony
Wied, BioGuide `W000829`, Voteview ICPSR `22383`, no ICPSR stored for him.
Official votes linked: 23,303 of 23,359. Voteview rolls with no clerk number,
left unlinked: 78,306. Clerk number present but no single official vote
matched: 11,944. Ambiguous matches: 0.

**Voteview relink (2026-09-26, exit 2):** approved rule applied from the
retained member file (no new download). Unlinked House and Senate rows fell
from 655 to 132. In Congresses 108–119, unlinked rows fell from 546 to 32
(16 people). Those 16 stay unlinked because the number Voteview printed
conflicts with an ICPSR already stored (often a `9` prefix on the same
digits) or the file itself gives that person two numbers. Examples: Ralph
Hall, stored `14828`, Voteview `94828`; Kevin Kiley, Voteview `22336` and
`92336`, nothing stored. BioGuide disagreements remain 0. Presidents remain
129 unlinked on purpose.

**Next, in order:** let the restarted `research-db sync-congress-bills` finish
Congresses 106 and 107. It now continues past one HTTP 5xx (106 SRES 218
cosponsors, BioGuide `C000269`) and records that part. GovInfo has no bill
files before 108, and GovTrack no longer publishes a bulk download. Then
compare counts and do the member field checklist. Moving
`core.committee_assignment` when two people are combined is already in the
code on `main` (it arrived with the Voteview load, pull request #78). The
tests for that move merged as `2ce035c` (pull request #86).

## Session handoff (2026-09-23)

Stop here. Committee membership is in the live warehouse. Do not start a second database. Voteview's loader is written (`research-db sync-voteview`, migration `e7c2a9d14b58`) and is not applied to port 5434. Next is that live load when asked, then CBO columns already inside the bill files.

**Merged:** #76 squash `cfcc8de`, `research-db sync-committee-membership`. Migration `c4e8a1b93d27` applied live with `research-db init-db` (expand only, parent was `b8c4e2a17f03`). Files are the three congress-legislators YAML files at commit `8a3c7e6987f890b32e56058f7ddbdf380860b4a3`, kept under `DATA_ROOT/congress/committee_membership/`.

**Live, this run (exit 0):** 559 committees (76 full committees, 483 subcommittees; House 327, Senate 227, joint 5); 3,895 current assignments; 0 unknown BioGuide ids; 531 roster-name notes. A second run inserted, updated, and deleted nothing. Shown person names did not change (0 rows display a roster name). People 12,770, bills 172,736, roll calls 23,359, member votes 7,384,589, and bill-text versions 135,136 were the same before and after.

**Known gap:** merging two people did not move `core.committee_assignment`. CI on #76 failed only on `test_merge_covers_every_table_that_references_a_person` for that reason. This branch's person-merge list includes that table and `core.voteview_member`. The live 3,895 seats were not rewritten.

**Next, in order:** Voteview is implemented and not loaded live. Person-merge now needs `core.committee_assignment` and `core.voteview_member` (both are on the merge list in this change). Apply migration `e7c2a9d14b58` with `research-db init-db` only when asked, then `research-db sync-voteview`. Then CBO columns already inside BILLSTATUS JSON. FEC person join stays gated. No website. Do not download `HSall_votes.csv`.

**Architecture guardrail (2026-09-23):** `docs/architecture/source-connector-boundaries.md` records the required source boundaries: provider HTTP only, Connector lifecycle/parsing, repository database operations, SQL in `sql/query/<source>/`, inventory + field checklist, and source tests. Do not grow `cli.py` or `repositories/legislation.py` with source-specific shortcuts; update the reuse catalog's obsolete Voteview scraper note during the Voteview cleanup.

## Session handoff (2026-09-22)

Stop here. Bill-text load for Congresses 113-119 is in the warehouse. Do not start extra databases.

**Warehouse:** one bare-metal PostgreSQL 17, port **5434**, database **`opendiscourse`** (~242 GB). App DSN `postgresql:///opendiscourse?port=5434`. Table files live in tablespace `odspace` on the large workspace volume (`~/workspace/data-lake/opendiscourse/pg17`). Census MCP Docker Postgres was removed (#69); do not start it.

**Merged this stretch:** votes 108-119 (#65–#67); MCP pin + no second Postgres (#68, #69); Story 11.3 bill-text Connector (#70); this handoff (#71).

**Live, verified:** 12,770 people; 45,535 memberships; **172,736** bills; 23,359 official roll calls (108-119 both chambers: House 119 = 676, Senate 119 = 897); ~7M member votes; **135,136** GovInfo BILLS text versions (113-119, all attached to a bill); ACS/geography still present. 117th House Letlow `L000555` is the known vote exception.

**Bill text follow-up (same day):** parser now trusts the filename when Dublin Core titles name the wrong Congress (#73). Rerun loaded the 3,297 skipped members (`stale_dublin_core` 3,291). **6** XML members are still unreadable (invalid token in the GovInfo zip). Coverage for 114-118 matches GovInfo manifests; 113 is 6 short (those files); 119 is live and growing (22,036 versions).

**FEC files (download only, 2026-09-22):** official zips from `https://www.fec.gov/files/bulk-downloads` into `DATA_ROOT/fec/bulk` (~21 GB, 102 zips: cn/cm/ccl/weball + pas2/oth/indiv 2000-2024, oppexp 2004-2024). `weblate` is 404 at FEC (not a real zip). Not registered, not staged, not joined to people (Epic 7 / `person_join` still gated). Legacy copies remain under `/mnt/storage`.

**Live bill text, first run (2026-09-22, 11:03–11:40 UTC, ~37 minutes):** `research-db init-db` applied `f4a7c2e8b619` then `b8c4e2a17f03` (expand only). First `sync-bill-text` downloaded **112** zips (~1.04 GB) and loaded **131,832** versions. That run was `partial`: 9 unknown 119th bills (text kept) and 3,297 members skipped because Dublin Core titles named the wrong Congress.

**Same-day rerun (after #73):** `sync-billstatus` then `sync-bill-text`. The 9 bills now exist and are attached. The 3,297 skipped members loaded under the filename. **Current totals:**

| Congress | Text versions |
|---:|---:|
| 113 | 13,751 |
| 114 | 16,080 |
| 115 | 18,498 |
| 116 | 20,446 |
| 117 | 21,402 |
| 118 | 22,923 |
| 119 | 22,036 |

**135,136** versions, **0** unattached. Outstanding: **6** unreadable 113th XML files (`BILLS-113hres148ih.xml`, `BILLS-113hres276ih.xml`, `BILLS-113s1339is.xml`, `BILLS-113sconres13is.xml`, `BILLS-113sres104is.xml`, `BILLS-113sres264ats.xml`) — invalid tokens in the GovInfo zip, not a missing download.

**Next (no website):** wrap existing projects, do not invent a second Congress DB. Research note: `docs/research/2026-09-22-existing-congress-research-stack.md`. Files landing under `DATA_ROOT` for the next Connectors: `congress/legislators/` (committee YAML), `congress/voteview/` (UCLA CSVs), `cbo/cost-estimates.xml`. Then stories: `sync-committee-membership`, type CBO from BILLSTATUS JSON, `sync-voteview` (ICPSR join). FEC person join stays gated. Scorecards later as derived marts.

## Session handoff (2026-09-19, end of day)

Done this session (all merged): folder and naming audit (#51, tests no longer write to the real lake, 109 fixture
strays moved to `<lake>/hold/test-fixture-strays-2026-09-19/`); rebuild-kit spec (#52); rebuild proofs (#53, #54:
Congress 108 bills, people, population estimates rebuild identical to live); ADR-0005 (#55, #56: order-independent
identity and names, reviewed by Fable and Codex). Codex review works again (`/codex:setup` shows ready).

State of things to know:
- **Nothing in the live warehouse was changed** by the proofs or ADR. The Stutzman duplicate is recorded in
  `inventory/identity_exceptions.yaml` (`applied: false`).
- **ADR-0005 progress (2026-09-19, later):** spec written (`_bmad-output/specs/spec-order-independent-identity/`, #58).
  Story 1 (identity fix, lock, Stutzman merge; spec `_bmad-output/implementation-artifacts/spec-10-1-identity-fix.md`,
  ignored by git) built: all three person writers resolve by any identifier under one lock
  (`repositories/people.py::resolve_person`, set-based in `promote_legislators`), conflicts go to
  `ingest.identity_conflict`, reviewed exceptions are read by loaders (`identity_merge.py`) and applied by
  `research-db merge-people [--dry-run]` (audit in `ingest.person_merge`). Live merge done, see the next bullet.
  **Story 2 built (2026-09-20, spec `_bmad-output/implementation-artifacts/spec-10-2-assertions-precedence-resolver.md`,
  applied to live 2026-09-20):** migration `b7e4c2a19d63` (expand only): `core.person_name_source`,
  `core.geography_name_source` (unique on entity, kind, dataset, vintage, `NULLS NOT DISTINCT`; evidence check: artifact
  OR payload, plus run), `catalog.attribute_precedence`, `catalog.name_display`, `name_source_id` pointers on
  `core.person` and `core.geography`, and guard triggers. `inventory/precedence.yaml` (synced by `init-db`,
  `precedence.py`) ranks the sources; `research-db resolve [--dry-run] [--entity person|geography]`
  (`repositories/names.py`, `sql/query/names/`) is the only writer of the displayed names and fails closed on an
  unranked dataset, kind or geography type. **Operator decision (2026-09-20): `core.person.full_name` shows the common
  name** (`display: [common, official]`); official is kept as an assertion and is the fallback. Guard scope is a
  decision, not an omission: the trigger applies to every role including the owner (it stops accidental writes, not a determined
  one: any session can `SET LOCAL opendiscourse.resolver = 'on'`). It has two rules: a change to `name_source_id` is always
  refused outside the resolver, and a change to the name columns is refused only for a row that already has a
  `name_source_id`, because the three geography writers still overwrite `name` until story 3 (which makes that rule
  unconditional). To delete assertions a resolved row points at, the wipe transaction sets that flag and nulls the
  pointer first. ADR-0005's column `UPDATE` revoke was not done: the app role owns the tables and no role can be
  created without a superuser. `merge_person` repoints a duplicate's assertions (colliding keys dropped and counted in
  `ingest.person_merge.counts`). No loader, no live data and no backfill changed: the tables are empty, so `resolve`
  changes nothing until stories 3 and 4 make loaders write assertions. Vintage is text ordered `COLLATE "C"`: loaders
  write zero-padded ISO forms (`2024`, `2024-09`). **Live apply (2026-09-20, operator approved):** `research-db init-db` at `a4d9e1c7b356` -> `b7e4c2a19d63`; people (12,770) and geography (49,742)
  fingerprints identical before and after, new tables empty, precedence synced (14 rank rows, 4 display rows), `resolve --dry-run` 0 changes;
  a nightly backup from 03:32 the same day exists. **Next:** story 3 (geography loaders, six writers incl. ACS `ingestion/census.py`), person loaders, backfill by rerunning
  loaders, kit verify.
- **Next, in order (original list):** (1) `bmad-spec` for ADR-0005 (done); (2) identity fix (done, see above); (3) then the rebuild kit
  (`_bmad-output/specs/spec-rebuild-kit/`), FEC as its last phase (needs a downloader; its 20 GB and 16 BILLSTATUS
  rows are registered under `/mnt/storage`); (4) OpenStates restore proof (10 GB retained dump) which also unlocks
  legislator terms (terms need OpenStates organizations).
- **Live change (2026-09-19, identity story):** migration `a4d9e1c7b356` applied to live (three new tables, expand only). The
  Stutzman exception was rehearsed with `merge-people --dry-run` on live (rolled back: 1 identifier, 0 sponsorships, 0
  memberships, 0 votes, as recorded), then applied: OCD id `ocd-person/21f03982-...` now belongs to `67e9e162...`;
  duplicate `b8b58549...` (Marlin Stutzman, OpenStates placeholder, metadata `canonical_baseline: openstates`, no other
  rows) deleted; audit row in `ingest.person_merge`. `core.person` is 12,770 and every person has a BioGuide id (this
  answers the "one person without BioGuide" open point). Nothing else in the warehouse changed.
- **Decided by the operator (2026-09-20):** `core.person.full_name` shows the common name ("Mike Lawler"); the official
  name ("Michael Lawler") is kept as an assertion beside it (`inventory/precedence.yaml`, person `display`).
  Reversing the choice is a precedence-file change (CAP-7), not a schema change.
- **Open, small:** `docs/data-inventory-2026-09-19.md` is untracked (written by an earlier session; commit or drop);
  `.agent/` is a tracked Antigravity copy of the skills (proposal: untrack); `data-lake/rebuild-proof/` (gitignored,
  42 MB scratch lake) can be deleted; the scratch Docker container `od-rebuild-proof` is stopped.
- Useful, saved: `sql/query/verify/*_fingerprint.sql` (`psql -v congress=108 -f ...`) compares a rebuild with live;
  proof method and results in `docs/rebuild-proof-2026-09-19.md`.
- Operator working style (stated this session): plain language, advice and a recommendation with every question,
  no jargon-heavy multiple choice; do routine engineering without asking; consult other models when unsure
  (Codex works; Fable reviewed ADR-0005).

**Resume prompt (after the identity story, 2026-09-20):** "Resume OpenDiscourse. Read `docs/PROJECT-STATE.md` (Session
handoff, bullet 'ADR-0005 progress'). Story 1 of ADR-0005 is merged and applied live. Story 2 (assertion tables,
`inventory/precedence.yaml`, resolver, write guard) is built; apply migration `b7e4c2a19d63` to live once merged. Next: story 3,
geography loaders write assertions (spec `_bmad-output/specs/spec-order-independent-identity/`, CAP-4). Use `bmad-build`.
`full_name` is decided: common name."
Working notes from story 1: run DB tests against one fresh throwaway container per full run
(`docker run ... postgis/postgis:17-3.5`, `OPENDISCOURSE_TEST_DATABASE_URL`), because reusing a database leaves
artifact history that breaks the downgrade tests; a change to `models/ingest.py` needs the migration head in three places in
`tests/test_persistence_foundation.py`; the `bmad-build` step files are rendered by
`uv run _bmad/scripts/render_skill.py`; three-reviewer review (blind, edge-case, verification-gap) found real bugs, keep it
for changes that touch live data.

## Operator backlog and priorities (2026-09-20)

Stated by the operator; work them in this order. Plain-language replies are mandatory (`AGENTS.md`, "Talking to the operator").

1. **Ingest data.** Votes for Congresses 108-119 first (wrap `unitedstates/congress`, both chambers; the Senate source is still an
   "idea", confirm its format), then bill text, committee membership, FEC. Every source: take **every field it offers**
   (rules and per-source checklists: `inventory/DATA-SPEC.md`, `inventory/fields/`). Unaudited sources are assumed incomplete
   (the operator says fields were dropped in the past without a reason); audit the loaded ones after votes.
2. **Names work, stories 3-5 of ADR-0005** (geography loaders, person loaders, backfill) only affect which name shows; do after votes.
3. **SQL out of Python strings.** Audit 2026-09-20 found about 186 lines of SQL in Python under `src/` (geography loaders about 85, `repositories/coverage.py` 57,
   `openstatesstage.py` and `votereconcile.py` about 33; migrations, tests and one-liners are fine). The geography part goes with story 3; then a small
   clean-up story plus a test that fails on new multi-line SQL strings. Also consider Postgres functions and triggers where they simplify.
4. **Later, on real data:** index placement (load first, index after, keep the indexes), data types, and benchmarks (`scripts/bench/`).
5. **Reusable installation and agent guidance:** every completed source must be runnable by a new user from an empty `DATA_ROOT`, using tracked commands and project skills. The shared skills already exist (`opendiscourse-connector`, `opendiscourse-provenance`, `opendiscourse-schema-change`, and `opendiscourse-testing`); the rebuild-kit spec requires the missing `opendiscourse-rebuild` skill. Add narrow source skills only where their upstream format has recurring traps (starting with GovInfo BILLS and FEC), and keep an install/source matrix. Evaluate MCP servers alongside skills: use MCP only for agent discovery, schema inspection, spot checks, and troubleshooting; deterministic Connectors remain the production downloader and loader. Congress and FEC MCP helpers may talk to those APIs. Do not run the official Census MCP: it requires its own Docker Postgres (`mcp_db`), which is not the warehouse. Census rows already in `opendiscourse` on port 5434 stay the source of truth. Trial community OpenStates MCP only in a sandbox with least-privilege credentials. Do not rely on unreviewed third-party skills or MCPs as the source of truth: a 2026-09-21 scan found no credible maintained source-specific skill set covering GovInfo, FEC, Census, and OpenStates.

## Story 11.3: GovInfo BILLS text Connector (built, live-loaded 2026-09-22)

`research-db sync-bill-text` downloads one GovInfo BILLS zip per Congress × session × bill type
into `DATA_ROOT` (Congresses 113-119; 108-112 have no BILLS bulk), keeps every XML member as
`core.bill_text_source_record`, and attaches `core.document` / `core.bill_document` to an
existing `core.bill` when Congress + type + number already exist. Unknown bills stay as
records and make the run partial; they do not create a bill. A later sync attaches those
records once BILLSTATUS has the bill (no re-download). One version identity is one record
(zip replaces a fallback XML row). Merged as #70. Migrations applied live 2026-09-22.
Live run: **131,832** versions, **112** zips, run `partial` (9 unknown 119th bills; 3,297
filename/Dublin-Core mismatches skipped). Counts in the 2026-09-22 handoff.

## Votes loaded live: Congresses 108-119, both chambers (2026-09-21)

Migrations `d5a1f8c37e26` and `c8e2a5f1b937` applied to live (expand only); fingerprints of `core.roll_call` (1,827), `fact.member_vote`
(473,490) and `core.person` (12,770) were identical before and after, and the totals afterwards were exactly the old rows plus the new ones.
`research-db sync-votes --chamber house|senate --congress N ...` (repeat `--congress`; one flag per Congress) then loaded, from the official
Clerk and Senate.gov XML, each file kept whole as a retained artifact (19,854 files, 1,215 MB under `DATA_ROOT`):

| | Roll calls | Individual votes |
|---|---|---|
| House 108-117 | 13,268 | 5,735,595 |
| Senate 108-117 | 6,586 | 658,258 |

On 2026-09-21, the official 118th and 119th loads completed and enriched the partial OpenStates rows in place:

| Congress | House roll calls / member votes | Senate roll calls / member votes |
|---|---:|---:|
| 118 | 1,241 / 539,642 | 691 / 69,096 |
| 119 | 676 / 292,310 | 897 / 89,688 |

`research-db coverage --congress 118 --congress 119 --json` at 2026-09-21T08:35Z confirms all four roll-call counts equal their current official indexes, with no roll call lacking individual votes. The House run remains `partial` only because of the pre-existing 117th Letlow exception below; the 118th and 119th House coverage is complete. The 118th and 119th Senate run succeeded.

Known, all reported by the run and not hidden:
- One House entry is not a person we hold: `L000555` "Letlow" is listed Not Voting on the opening roll call of the 117th (Luke Letlow died
  before he was sworn in). The vote is kept whole in `core.roll_call_source_record`; the roll reads 6 typed of 7 Not Voting. It keeps the
  117th House run at "needs a look" (exit 2) until a reviewed-exception mechanism exists (deferred; this is its first real case).
- Senate roll 2003-262: the vote menu dates it 27 June, its own file 26 June (an upstream discrepancy).
- Senate roll 2020-216: the file's totals are blank but it lists 100 Not Voting entries.
- Speaker elections and procedural outcomes have no plain pass/fail: `result` is empty, the exact word is in `vote_result` (10 House in 109-117, 44 Senate).
- The full 108-117 House load took a bit over an hour (faster than the 5-hour estimate).

## Goal

A reusable, provenance-backed research database for U.S. political and policy
research that other people can bootstrap onto their own servers. Facts must trace
to immutable source evidence. Later, on top of it: NLP and vector search over bill
text, vote summaries, politician voting profiles, and scorecards.

**Now:** build the database and its ingestion workflows: complete, trustworthy,
idempotent, fast, portable. Do not build scorecards, NLP, or analysis yet. Do not
code for one specific analysis; build generic, extensible pieces (Connector, run
ledger, load strategies, coverage checks) that later models can sit on.

## Decisions (operator-approved)

1. **Scope:** federal legislation for **Congresses 108-119** (2003 to now). GovInfo
   BILLSTATUS bulk starts at the 108th (to be confirmed against manifests in
   Story 9.3). The approved FEC programme targets each available equivalent
   official cycle from 2000–2024, but its pilot, model, transfer, and identity
   gates remain separate. Census, ACS housing, crime, FRED are useful but
   later; crime is not part of the FEC/OpenStates programme.
2. **Wipe and re-ingest is allowed** for untrustworthy derived data (unverified
   legacy caches, partial/failed-run output, rows written by reverted AGY code).
   No need to ask first; record what was wiped. Do not redo the loaded
   Census/CBP/TIGER/PEP/DHC data without cause. Never delete or overwrite retained
   artifact files (raw evidence).
3. **Idempotency and speed:** load strategy depends on grain (Story 9.1 / ADR-0003,
   pending a benchmark on one real dataset):
   - bulk facts and staging: reload by partition (COPY to a temp table, validate,
     delete-and-insert the slice in one transaction); fastest, no update bloat.
   - entities other tables reference (bill, person, roll_call): set-based upsert
     from a temp table touching only changed rows; wiping would change UUIDs and
     break foreign keys.
   - raw downloaded bytes: never wiped; reused unless the remote checksum changed.
4. **Scorecards:** allowed later only as derived `mart` outputs over evidence-backed
   rows with transparent indicators; never a corruption score as a schema domain or
   an opaque composite. Needs its own spec (CAP-9). Spec amended 2026-09-19.
5. **Run tracking:** `ingest.run`/`ingest.artifact` exist but lack per-table and
   per-period detail and `code_version` is blank. Story 9.2 adds `ingest.run_target`.
6. **Keep raw bill text** as immutable artifacts + `core.document` now; embeddings and
   vector search later (keep `real[]`, ADR first).
7. **Do not trust Gemini/Antigravity (AGY) output.** Thousands of lines of its code
   were reverted after Codex review. Verify independently; do not delegate to it.
8. **Process:** BMAD is the software SDD; `inventory/` is the data SDD; ADRs record
   decisions. LLMs propose, the operator decides; disagreements are settled by tests
   or benchmarks, not by asking another model. The operator delegates judgment:
   do the right thing rather than adding restrictions or asking permission for
   routine engineering steps. Merge when asked and CI is green.

## What happened (so nobody repeats it)

- AGY merged Story 1.7 (#25), FRED 2.2 (#18), FRED 2.3 (#20), OpenStates 8.2 (#22)
  to `main` unreviewed. Codex audited: 1.7's downgrade deleted evidence and bulk
  refresh overwrote files; 2.2 hard-coded FRED in `registry.sync`; 2.3 left stuck
  leases; 8.2 skipped snapshot validation and mis-keyed memberships.
- PR #26 reverted all four (main = `910823b`). Story 1.6 (AGY-authored tests, PR #24)
  was kept by Codex as sound; treat as unverified until re-checked.
- Story 1.7 was rebuilt by Codex on `fix/1-7-immutable-artifacts` (two reviews, see
  its spec). Data written by the reverted OpenStates/FRED code may still be in the
  database (`ingest.run.code_version` is blank, so runs can't be attributed).

## Data on the cluster (audit 2026-09-19, port 5434, 234 GB)

| Area | Loaded | Gap |
|---|---|---|
| Congress bills | 108th-119th, 172,709 bills (GovInfo's 172,703 plus 6 from another source), Story 9.5; every bill's full record plus CRS summaries, laws, related bills and amendments, Story 9.5b | 6 surplus 119th bills, see "Story 9.5"; CBO estimates, committee reports, recorded votes, alternate titles are in the record but not typed |
| Roll calls / member votes | 108th-119th both chambers, official Clerk and Senate XML (see "Votes loaded live") | 117th House Letlow `L000555` exception; committee votes are a later source |
| People | 12,771 (12,770 with BioGuide; loaded 2026-09-19, Story 3.1) | 1 baseline person has no BioGuide; politician joins still gated (Story 3.2) |
| Member terms | 45,535 memberships (41,545 House, 3,990 Senate, 1789-present), 740 posts, 690 divisions, Story 3.3; `coverage` memberships 100% for 108-119 | 1,340 terms have no post (unknown district in the source); committee membership not loaded |
| FEC | 102M legacy `stage.fec_row` rows (unattributed; not reproducible project evidence) | Do not promote/use legacy rows. The approved programme starts with official pilot evidence, then targets available 2000–2024 families through capacity/reconciliation/identity gates. |
| GovInfo BILLSTATUS zips | 96 zips, 574,316,859 bytes (574 MB, 548 MiB; measured 2026-09-19 from the current registry rows) downloaded from govinfo.gov into `DATA_ROOT` and registered (Story 9.5); every zip matches GovInfo's directory manifest | none; the legacy lake copy is no longer an input |
| OpenStates | 10 ok, 5 partial, 3 failed runs | coverage unmeasured; promotion reverted |
| FRED | 135 ok, 6 failed (HTTP 400/500) | some series missing |
| Treasury yields | 29 ok, 24 failed | parser broke ("no recognizable rate table") |
| Census ACS/CBP/TIGER/PEP/DHC | loaded (ACS 281M rows) | no coverage check; most complete area |

Story 9.3 adds `research-db coverage` (first measurement below).

## Decision: fresh start, download from origin (2026-09-19)

Operator decision: the project ships only ingestion that downloads from the original
government source into the user's configured `DATA_ROOT`, then inventories and ingests it
(see AGENTS.md policy and `docs/data-acquisition-plan.md`). Old data on the operator's
server (the legacy lake under `/mnt/storage/data-lake/government`, the `~/workspace/government`
checkout) is not an input to the project. It is being discarded rather than organised; what
is registered in `ingest.artifact` stays until a Connector re-downloads and replaces it.

Discarded work: the lake registry, legacy roots and prune tooling (closed PR #42) were built
to organise that server's data; they are parked locally and will not ship.

**Known debt** (modules that read an optional local legacy cache; replace with Connectors, do
not extend). The fixed `/mnt/...` paths are gone (2026-12-18): `audit.py` `ROOTS`,
`ingestion/fec_bulk.py` and `legvalidate.billstatus_root()` now resolve under the optional
`LEGACY_LAKE_ROOT` setting and find nothing when it is unset. The BILLSTATUS debt is
now replaceable (Story 9.5): `legvalidate.billstatus_root` and its users (`legarchive`,
`govbackfill`, `legload`, `legreconcile`, `govplan`) and their CLI commands (`validate billstatus`,
`plan billstatus`, `backfill-billstatus`, `reconcile billstatus`, `load-billstatus`) are
superseded by `research-db sync-billstatus` and can be removed next. Two things still import
from them, so move those first: `coverage.py` uses `legreconcile._bill_details`, and
`congresshealth.billstatus_coverage` reads run parameters (`congress`, `coverage`) that only the
old loader wrote (it is 119-only and superseded by `research-db coverage` / `loaded`).
`research-db coverage` finds downloaded zips through the artifact registry instead of a fixed path.

## Coverage report (Story 9.3, first measurement 2026-09-19)

This snapshot is 2026-09-19. Bills (Story 9.5) and memberships (Story 3.3) were
completed later that day. Official House and Senate roll calls for 108-119 were
completed 2026-09-21; see "Votes loaded live". Do not use the roll-call,
membership, or 108-117 bill figures below as current warehouse state.

`research-db coverage [--congress N] [--refresh-official] [--json]` is warehouse read-only (it only writes metadata caches). Expected counts are
official: GovInfo BILLSTATUS manifests (bills), Senate.gov vote menus and House Clerk index (roll
calls). Actions (`lake_archive`, counted in the unverified BILLSTATUS zips) and members
(`legislators_yaml`, term overlap by BioGuide id) have no official manifest and are labelled so.
Official counts are cached in `data-lake/opendiscourse/meta/coverage/official.json` (current
Congress and year expire after a day); `latest.json` holds the last report.

- **The 108th start is confirmed:** GovInfo's BILLSTATUS root lists Congress folders 108-119 only.
- **Bills:** 108-117 loaded 0 of 10,637-17,828 each (about 134K bills in total); 118 is complete
  (19,315); 119 has 18,058 of 18,956 (898 missing).
- **Lake vs official:** the BILLSTATUS zips match the official manifest exactly for 108-112, 114,
  116, 118; short by 1 (113, 115), 11 (117) and 904 (119). This replaces the earlier "2,831
  missing" figure for the 119th.
- **Actions:** 118 and 119 equal the lake counts; 108-117 not loaded. The 119th has 6 more bills loaded (18,058) than the lake holds (18,052); the extra six came from a source other than these zips and are unexplained.
- **Roll calls (superseded 2026-09-21):** this snapshot had only partial OpenStates
  118th/119th rows. Official Clerk and Senate XML for 108-119 are now loaded;
  see "Votes loaded live".
- **Members:** `core.membership` is empty: 0 of about 545-560 members per Congress. People are loaded
  (Story 3.1) but no terms.
- **Unattributed:** 286 of 287 runs have no `code_version`; `stage.fec_row` about 101.7M rows.

Roll-call "expected" is the highest number on the official index, so it counts every recorded
call, including ones the source loaders may legitimately skip; check that before treating the
House gap as a loader bug.

## Story 9.5: BILLSTATUS Connector (built and run live, 2026-09-19)

`research-db sync-billstatus [--congress N] [--bill-type T] [--download-only]` is the whole
download -> inventory -> ingest workflow for GovInfo BILLSTATUS (spec
`_bmad-output/implementation-artifacts/spec-9-5-billstatus-connector.md`; code
`ingestion/billstatus.py`, `providers/govinfo.py`, `providers/paced.py`,
`repositories/billstatus.py`). Exit code 0 complete, 1 failed (rerun resumes), 2 loaded but
coverage incomplete.

- **How it decides:** one HEAD per zip (size and `Last-Modified`) against what the registry
  recorded; an unchanged, origin-verified zip is never downloaded again; a registry row with no
  recorded origin state is re-verified by download; each zip is compared with GovInfo's directory
  manifest and the verdict is stored on the artifact (`metadata.coverage`).
- **Refresh:** a changed zip is a new artifact version. Child tables (actions, sponsorships,
  committees, subjects) key on `source_artifact_id`, so the Connector deletes the older versions'
  rows for the bills it rewrites in the same transaction; without that every refresh would
  duplicate every row. Observed live: GovInfo regenerated the 119th `hr` and `s` zips during the
  session; the Connector replaced 294,354 rows for 15,931 bills. **Known cost:** a refresh reloads
  every bill in the zip (about 4.5 minutes for the 119th), not only the changed ones; skipping
  members by content hash is the next optimization if it matters.
- **Live result:** 96 zips (the first pass fetched 572,533,669 bytes; GovInfo has since regenerated the 119th zips, so the current total is the 574,316,859 above and drifts; `du` on the folder also counts superseded versions, 591 MB), 172,703 XML files in the official manifests;
  172,709 bills, 929,756 actions and 2,272,151 sponsorships (every one resolved to a person by BioGuide) loaded for Congresses 108-119 at about 60 bills/s. `research-db
  coverage`: bills loaded equal expected for every Congress 108-118, and every Congress's
  actions equal the zips. A no-op rerun downloads nothing and loads nothing (about 2 minutes,
  mostly the 96 paced HEADs).
- **The 119th surplus (6 bills, 18,962 loaded vs 18,956 official):** H.R. 6, 9, 11, 13, 16, 19,
  "Reserved for the Speaker/Minority Leader", loaded earlier from a `congress.gov` source
  (`metadata.source`), with no identifiers and so no provenance. They are not in GovInfo's
  BILLSTATUS manifest. Left in place; give them provenance or drop them when the Congress.gov
  API Connector is built.
- **What the live run found:** (1) 13 GovInfo files (113th `hr` 1, 115th `hr` 1, 117th `hr` 11: the
  House's reserved numbers) spell identity `<billType>/<billNumber>` instead of `<type>/<number>`;
  the parser skipped them and the run reported partial (exit 2) rather than hiding it. Fixed in
  `parse_billstatus_xml` and `legreconcile._bill_details`; the earlier coverage figures "lake short
  by 1, 1, 11" were these files, not missing data. (2) The 16 registered 118th/119th artifacts
  pointed at legacy-lake files that no longer exist; each was re-downloaded from the origin as a new
  version (v2) and its rows re-loaded and replaced (734,021 child rows superseded). The old v1
  registry rows remain as history and point at missing files; nothing references them.
- **Speed:** the first real load ran at 15 bills/s. A profile showed 27% of the time re-reading SQL
  files and a third of the round trips repeating sponsor lookups; `_query` is now cached and
  sponsor lookups are memoized per run (2.1x in the same profile).
- **Ledger and locking:** every committed batch updates the run's `ingest.run_target` for that
  Congress (`partial` until all of its zips finish, then `succeeded`), so a killed or failed run
  shows the work it really did in `research-db loaded`. A session advisory lock allows one
  `sync-billstatus` at a time (a second fails at once with a clear message). Only strictly older
  artifact versions are ever superseded.
- **Known limitations:** `core.bill_document` (text-version links) has no artifact provenance, so a
  refresh adds text versions but cannot retract one a newer BILLSTATUS file drops; upstream only
  adds text versions, so this is accepted for now (a provenance column is the fix if it ever
  matters). A refresh reloads the whole zip (see above). Concurrent `sync-billstatus` is refused
  rather than merged.
- `ingest.run.code_version` on the backfill runs reads `<sha>-dirty` because docs were being
  edited (tracked files differ); the SHA is the right commit. Runs before 9.2 stay unattributed.

## Story 11.1: House roll-call votes from the Clerk's XML (built 2026-09-20, loaded live 2026-09-20/21)

Spec `_bmad-output/implementation-artifacts/spec-11-1-house-votes.md` (git-ignored). Command:
`research-db sync-votes --chamber house [--congress N ...] [--download-only] [--batch-size N] [--pace S]` (exit 0 clean, 1 failed and a rerun resumes,
2 loaded but something needs a look). The Senate (Story 11.2, next section) is the second entry of `ingestion/votes.py::VOTE_CONNECTORS`.

- **Code:** `providers/clerk.py` (listing and HEAD, paced), `ingestion/house_votes.py` (Connector, dataset `congress.house_votes`),
  `ingestion/house_vote_parse.py` (XML to the lossless record and typed rows; reuses `billstatus_record`, which gained an optional
  `list_tags`), `repositories/votes.py` + `sql/query/votes/`, migration `d5a1f8c37e26` (expand only; downgrade refuses while official
  rows exist), field checklist `inventory/fields/congress.house_votes.yaml`. `unitedstates/congress` was read for URLs and formats only.
- **Shape:** one retained artifact per XML file (`house-roll-<year>-<NNN>.xml`, about 15,600 files, roughly 1.3 GB). `core.roll_call_source_record`
  holds the whole record (one row per artifact; a row means fully loaded, plus `unresolved_bioguide_ids`, so a rerun retries unknown ids).
  `core.roll_call` gained the typed header and totals; `core.roll_call_party_total`; `fact.member_vote` gained `position_raw` and the party,
  state and printed name at the vote. New keys are `us-<year>-lower-<n>`, the form OpenStates rows already use, so an existing row is
  enriched in place (same `roll_call_id`); official time, question and result replace the provider's, and provider votes for people the
  file does not list stay (count differences are in the run result, not hidden).
- **Verified against the real Clerk (2026-09-20, disposable database, not the live warehouse):** the OpenStates key mapping holds on 5 of 5
  samples (same time, question and result). The whole 108th Congress loaded: 1,221 files (101 MB), 529,406 member votes, 0 unknown
  BioGuide ids, 0 count disagreements; stored records equal their XML (0 mismatches, `tests/test_house_votes_record_corpus.py`); a rerun
  downloaded and loaded nothing. Measured: about 13.5 minutes for that Congress (about 7 for the origin check, 4 to download, 8 to load, at 0.1 s
  pace; the origin check took about 0.34 s per file), so 108-119 is about 3 hours at 0.1 s and about 5 hours at the default 0.25 s.
  **Rerun cost:** every rerun still makes one paced HEAD per file (to see a refresh) and hashes each retained file, even when nothing
  changed; from those measurements a full 108-119 rerun at 0.25 s is about 2 hours (an hour or so at 0.1 s), and loading nothing.
  Use `--congress N` to rerun one Congress (about 10 minutes).
- **Findings:** (1) OpenStates' House votes are incomplete: for `us-2024-lower-28` it holds 340 of the 431 members the Clerk lists; the official load
  fills the gap. (2) With gzip accepted the Clerk answers HEAD with a 20-byte length; the client asks for `identity` (tested).
  (3) 2 of 286 sampled files have an action date in a different year than their folder, so the year comes from the URL. (4) Speaker elections
  have candidate names as votes and candidate tallies (kept as `position_raw`, position `other`, tallies in the record).
- **Live run:** done 2026-09-20 (108-117) and 2026-09-21 (118-119). Counts and the Letlow
  exception are under "Votes loaded live". `plans.yaml` was not changed because a plan needs a
  `plans.py` handler and the spec forbids touching `plans.py`. `research-db coverage` expects
  the Clerk's highest roll number per year, so a roll the Clerk lists but does not serve would
  show as a gap (it is also in the run result under `not_published`).

## Story 11.2: Senate roll-call votes from senate.gov's XML (built 2026-09-20, loaded live 2026-09-20/21)

Spec `_bmad-output/implementation-artifacts/spec-11-2-senate-votes.md` (git-ignored). Command: `research-db sync-votes --chamber senate`
(same options and exit codes as the House). It is the House Connector's base, not a copy: `ingestion/roll_call_votes.py` now holds the ten stages,
the ledger, resume, lock and result once; `house_votes.py` and `senate_votes.py` are small subclasses (listing, file naming, parser, save, member
identifier). What changed in the House tests and SQL: the migration head pin (four test files), the capacity-gate patch target (now the shared module), one new House test (the official `result` replaces a stale provider one), and in `roll_call_count_disagreements.sql` (Guilty / Not Guilty counted as yea / nay, any letter case) and `upsert_house_roll_call.sql` (`result` is now replaced by the official value, NULL included, no longer kept when the official word is not a plain pass or fail).

- **Code:** `providers/senate.py` (menus and per-file origin state), `providers/remote_roll.py` (shared `RemoteRoll` and error types; `clerk.py`
  re-uses them), `ingestion/senate_vote_parse.py`, `ingestion/senate_votes.py` (dataset `congress.senate_votes`), `repositories/votes.py`
  (`save_senate_roll_call`, shared `_save_roll_call`), `sql/query/votes/*senate*`, `lis_people.sql`, `link_senate_roll_call_bills.sql`,
  migration `c8e2a5f1b937` (expand only: 19 nullable `core.roll_call` columns for the document, amendment, tie-breaker and long-text fields, 3 on
  `fact.member_vote`; downgrade refuses while Senate detail exists), checklist `inventory/fields/congress.senate_votes.yaml`.
- **Shape:** 8,174 files for 108-119 (the 24 menus; about 0.2 GB), one retained artifact each (`senate-roll-<year>-<NNN>.xml`, saved as
  `<DATA_ROOT>/congress/senate_votes/<year>/vote_<C>_<S>_<NNNNN>.<sha>.xml`). The whole record is in `core.roll_call_source_record` (same table as
  the House). Senators join on the LIS member id through `core.person_identifier` namespace `lis` (328 senators loaded by `research-db load-legislators`, which reads the legislators YAML), never on names. A senator
  entry with a missing or unknown LIS id is not created, is listed in the result (`unresolved_lis_member_ids`, `(no lis_member_id) <printed name>`
  for a missing one) and the run is `partial`; no exceptions mechanism was built (none is needed so far: every id in a 287-file sample across all
  24 sessions resolves). The Vice President's tie-break is `core.roll_call.tie_breaker_by/_vote`, never a member vote. Guilty, Not Guilty and
  Present keep their word in `position_raw` with `position` = `other`. `core.roll_call.bill_id` is set from the document block when it names a
  bill (H.R., S., H.Res., S.Res., H.Con.Res., S.Con.Res., H.J.Res., S.J.Res.) that `core.bill` holds, by Congress, type and number; older files
  with no `document_congress` use the roll call's own Congress. It is re-run at the end of each sync so a bill loaded later gets linked.
  The column `core.roll_call_source_record.unresolved_bioguide_ids` also holds LIS ids for the Senate (kept the name; it has a column comment).
- **OpenStates match:** all 427 existing Senate roll calls (`us-<year>-upper-<n>`) equal the official menu's roll number of that calendar year, same
  day (checked 2026-09-20 against all 24 menus), so they are enriched in place. **Finding:** the OpenStates Senate times are 12 hours early for
  afternoon votes (it dropped the PM: `us-2023-upper-196` is 09:34 UTC, the official vote was 5:34 PM Eastern = 21:34 UTC); the official time
  replaces it for the 427 matched rows; other OpenStates Senate rows (any it adds later, until a file is loaded for them) keep the wrong time. Existing OpenStates member votes that the file also has are replaced by the official ones (evidence, party, state and name at the vote).
- **Origin quirks found live:** (1) senate.gov HEAD gives no `Content-Length` (identity) or the gzip length, so the client reads the size from an
  identity GET whose body it does not read; (2) 13 of the first 1,588 files (the largest, 60 KB and up) are served chunked with no length, so the
  client reads the body once and uses its length; (3) a missing file or menu is a 301/302 to an HTML "not available" page, so redirects are not
  followed and mean "not published". The size is checked again after download.
- **Verified against the real Senate (2026-09-20, disposable database, not the live warehouse):** the 118th and 119th Congresses: 1,588 files
  (46.5 MB), 158,784 senator votes, 0 unknown LIS ids, 0 disagreements with the menu, 0 count disagreements, 5 copied OpenStates rows enriched in
  place, 14 roll calls linked to the 4 copied bills; `research-db coverage` shows loaded equals the menu (118: 691 of 691, 119: 897 of 897);
  `tests/test_senate_votes_record_corpus.py` on all 1,588 files: 0 mismatches. The first run stopped `partial` on the 13 chunked files, the fix was
  tested, and the rerun downloaded exactly those 13 and reused the other 1,575. Time: about 19 minutes at 0.1 s pace for the first run (the origin
  check about 8, download and load the rest); a full 108-119 run is roughly 2 hours at the default 0.25 s pace, a rerun about 1 hour.
  15 of the 1,575 roll calls have a result that is not a plain outcome (Point of Order Well Taken, Veto Sustained, Decision of the Chair
  Sustained): `result` is NULL and `vote_result` holds the word, listed under `parse_problems`.
- **Result mapping:** `normalize_result` maps a positive ending (agreed to, confirmed, passed, adopted) to `pass` unless "not" stands directly before it (`fail`); rejected, failed, defeated are `fail`; anything else is NULL. Every `vote_result` in 1,883 files (the loaded 118th/119th and a 287-file all-era sample) was classified on purpose; the odd ones: Veto Sustained, Veto Overridden, Point of Order (Not) Well Taken, Decision of Chair (Not) Sustained, Objection Not Sustained, Not Guilty stay NULL (their meaning is not a plain pass or fail); Bill/Joint Resolution Defeated and Motion to Table Failed are `fail`; 15 rolls have no result at all.
- **Live run:** done 2026-09-20 (108-117) and 2026-09-21 (118-119). Counts are under "Votes loaded live".
  `plans.yaml` was not changed, as in 11.1 (a plan needs a `plans.py` handler and the spec forbids
  touching it). No party totals are stored (the Senate file has none and none are derived).

## Story 9.5b: lossless BILLSTATUS records and typed promotion (built and run live, 2026-09-19)

Spec `_bmad-output/implementation-artifacts/spec-9-5b-billstatus-lossless.md`; code
`ingestion/billstatus_record.py` (lossless XML -> JSON and the checks), `ingestion/billstatus_sections.py`
(typed extraction), `repositories/legislation.py::_save_promoted_sections`, migration `e2b7d4a9c815`.
No new command: `research-db sync-billstatus` does it.

- **Why:** a survey of all 172,703 files found 418 distinct element paths; the old parser read about
  60. CRS summaries, amendments, related bills, laws, CBO estimates, committee reports, alternate
  titles, action detail (committees, recorded votes, calendar, source system) and all but the first
  text format were being dropped at load.
- **`core.bill_source_record`:** the whole file as jsonb, unique on `(source_artifact_id, source_member)`,
  written last in each bill's batch transaction, so **a record row means the member is fully loaded**
  (`normalize` resumes by it). A refresh supersedes the older version's record and typed rows for the
  bills it rewrites, in the same transaction (`supersede_bill_children` now clears nine tables).
  Encoding: leaf text stripped of layout whitespace; `item`, `summary`, `link`, `amendment`,
  `recordedVote`, `committeeReport` are always arrays, any other repeated tag too; `dc:` prefix for the
  Dublin Core namespace; attributes as `@name`, text beside children as `#text` (none exist in the corpus);
  text after a child element raises (the member is reported malformed) instead of being lost.
- **Typed tables:** `core.bill_summary` (HTML text kept), `bill_law`, `bill_related_bill` (type lower-cased so
  it joins `core.bill`; relationships as jsonb), `bill_amendment` (sponsor by BioGuide id only, no `person_id`:
  join through `core.person_identifier` at query time). The 13 old-style files
  (`summaries/billSummaries/item`) are covered for summaries. 173 amendments in 115hr3354 repeat
  their scalars (`number`, `congress`, `type`); the typed row takes the first, the record keeps all.
- **Live run (2026-09-19):** migration applied; `sync-billstatus` over all 96 zips reloaded every bill once
  (idempotent: bills 172,709, actions 929,756, sponsorships 2,272,151 unchanged, no duplicates), 0 malformed,
  exit 0. Result: 172,703 records (923 MB with indexes; the 6 surplus 119th bills have none, as they have no
  zip member), 189,511 summaries, 4,278 laws, 142,399 related bills, 67,956 amendments. The run's
  `ingest.run.code_version` reads `7b10ec9...-dirty`: it started before the commit `586f0f6` that holds this
  code, from the same working tree.
- **Verification:** every stored record was compared with its XML member (0 mismatches, 0 missing, 0 bad
  `record_sha256`) and each typed table's total equals the XML element count exactly. Standing checks:
  `tests/test_billstatus_record.py` (14 real fixtures chosen by set-cover over the 418 paths) and the slow
  `tests/test_billstatus_record_corpus.py` (`uv run pytest -m slow tests/test_billstatus_record_corpus.py`,
  about 25 minutes; every member of every zip under `DATA_ROOT`; skips when there are none; both tests
  set `pytest.mark.timeout(3600)` because the suite default is 60 s).
- **Known limitations:** the 13 old-style files' committees and subjects (`committees/billCommittees`,
  `subjects/billSubjects`) are in the record but not in `bill_committee`/`bill_subject`. `save_billstatus_bill`
  writes the record and typed sections on the connection path only (the SQLAlchemy path used by the old fixed-path
  loaders does not). A refresh still reloads a whole zip. Not yet typed: CBO estimates, committee reports,
  recorded votes, alternate titles, text formats, notes (each is one more section function and table).
- **What else exists to acquire** (votes, terms, bill text, amendments detail, FEC linkage, floor statements,
  lobbying, elections, and the legacy-lake items to remember): `docs/data-source-map.md`.

## Story 3.3: member terms, posts and divisions (built and run live, 2026-09-19)

Spec `_bmad-output/implementation-artifacts/spec-3-3-member-terms.md`; code `ingestion/legislator_terms.py`
(parsing and the placement rules), `ingestion/legislators.py` (`_term_rows`, `publish`),
`repositories/people.py::promote_terms` and `sql/query/people/*term*.sql`, migration `f3a8c5d1b7e2`.
No new command: `research-db load-legislators` now loads terms after identifiers, from the same two
retained YAML artifacts.

- **Model:** one `core.membership` per term (person by BioGuide only, House or Senate organization,
  `role` representative/senator, term start and end dates, `metadata` with state, district, party,
  Senate class, state rank, how it began or ended, caucus, party affiliations). Where it was served
  is a `core.post` on a `core.division` with an OCD id: state, `state:xx/cd:N`, `state:xx/cd:at-large`
  (district 0), `district:dc`, `territory:pr|gu|vi|as|mp`, and the historical `territory:dt|ot|pi`
  (upstream codes DK, OL, PI). Every id form was confirmed against the OCD registry we already hold in the
  `openstates` database; none is invented. Senate posts are per state and class ("Senator, Class 1");
  several members can share one post (multi-member at-large). Territory and DC posts ignore the district
  number. A term with an unknown district (`-1`, 1,340 terms) keeps its state and gets no post.
- **A division id names a place, not a boundary.** `cd:7` of Washington means different geography before
  and after each redistricting; the membership dates say when. District geometry and crosswalks by
  vintage are a later story.
- **Idempotency:** unique keys `membership_term_key` (person, organization, role, start date, where the row
  has artifact evidence) and `post_organization_division_label_key`. Same bytes: nothing changes. A new
  upstream version updates an edited end date, party or post and moves the row's evidence to the newest
  artifact, and adds new terms; a term removed upstream is not retracted (accepted for now). House and
  Senate organizations are looked up (US `lower`/`upper`, exactly one each) and the load fails naming
  `load-openstates-organizations` if they are absent or ambiguous. An unknown jurisdiction code is
  reported (`terms_unknown_jurisdiction`) and the run is `partial`, never guessed.
- **`research-db coverage`:** a membership now counts for a Congress by its session id (old rule) or, with no
  session id, by term/Congress date overlap, the rule `expected_members` already used. Memberships are 100%
  for Congresses 108-119.
- **Live run:** migration applied; 45,535 terms staged, 45,535 memberships created, 690 divisions, 740 posts,
  0 unresolved BioGuide ids, 0 unknown jurisdictions; the immediate rerun changed nothing (45,535
  unchanged). Spot checks matched (Cantwell: WA-1 then five Senate terms; Pelosi: CA-5, CA-8, CA-12, CA-11).
  The vendored checkout is at `8a3c7e6` (2026-09-03).
- **LIS ids are not a gap.** Only senators have one (328 in all); every one of the 254 senators who served
  since 2003 has it. The earlier "fix the LIS crosswalk first" note was wrong.
- **Not done:** committee membership (`committee-membership-current.yaml` is current-only; committees
  exist as OpenStates organizations), social media, district offices, district geometry.

## Sources review, backup risk and branch cleanup (2026-09-19)

**Backups (fixed 2026-09-19).** The OpenDiscourse database (238 GB) had no working backup. The operator decided:
one copy only, rebuild the big layers from raw files, no point-in-time recovery. Built and proven:
`scripts/ops/backup_opendiscourse.sh` (nightly 03:30 from the operator's crontab; about 0.75 GB; writes to
`/mnt/storage/data-lake/backups/opendiscourse/`, never the root disk; exactly one copy, replaced only after a
verified new dump) and `scripts/ops/restore_drill.sh` (restores into a throwaway container and compares row counts;
**passed**). The database is also crash-safe for power cuts (fsync on, clean WAL replay, auto-start, healthy RAID 5);
a UPS is the remaining real protection. Details, open options and the power-loss findings:
`docs/storage-and-backup-plan.md`. Not yet done: the rebuild kit (below) that must exist before the rebuildable `stage`
duplicates (about 37 GB) may be dropped, and an optional off-machine copy (Google Drive via `rclone`, needs the
operator to sign in).

1. **Sources review.**   `docs/research/2026-09-19-chatgpt-sources-review.md` was evaluated and decided in
   `docs/adr/0004-source-catalog-and-tool-policy.md`: architecture unchanged; the source catalog (with a size
   estimate and a `verified_on` date per source) and the tool matrix in `reuse.md` become the acquisition map;
   the review's ~26 domains are catalog entries, not a build order; `censusdis` stays rejected as a dependency;
   the small disclosure and `pyCFR` repos are reference only; Parquet is at most a derived side cache after its
   own ADR; Prefect is not adopted (the review wrongly said we use it). Sequencing stays `v1-scope.md`.
   After the operator asked for less caution about tools, the tool positions were softened the same day: "evaluate and adopt if good" instead of "reference only", and a Parquet benchmark is planned because size is a real constraint (ADR-0004, revised).

**What we already have for "bill details and amendments".** Bill details: complete (every field of every
BILLSTATUS file is in `core.bill_source_record`; actions, sponsors, cosponsors, committees, subjects, summaries,
laws and related bills are typed). Amendments: the per-bill list is loaded (67,956, with sponsor and latest
action). **Not yet:** full amendment records and text (Congress.gov API), bill text (GovInfo BILLS), committee
report and hearing text, and typed CBO estimates and committee reports (already in the record).

**Branch cleanup.** Local and GitHub now hold only `main` (plus dependency-bot branches) and the parked
`wip/lake-registry-homelab`. Deleted: every branch whose PR was merged or whose content is on `main`, and every
AGY (Gemini) branch: 1.6 (`8805f93`), 1.7 (`32d8e1f`), 2.2 (`fe3847e`, refinement `385799b`), 2.3 (`324915d`,
`f33a430`), 8.2 (`ffeacd8`, refinement `e5994dd`) and `revert/agy-unsafe-merges` (`70f34e0`). Their merged
versions remain in `main`'s history (and were reverted in #26); the SHAs are noted only so a mistake can be
undone soon after (`git branch <name> <sha>` works while the commits are still in the reflog or on GitHub).
Nothing on those branches is wanted: AGY output is not trusted (rule 7 above). The dependency-bot PRs (#11,
#12, #14, #31) are automatic and untouched.

**Operator preferences (restated 2026-09-19; they apply to every session).** Keep the project organized: proper
folders and consistent file and command names. Use established libraries and upstream GitHub tools for
downloading and extracting data instead of writing our own; do not limit the tools we consider. Store all
downloaded data so nothing is lost (raw files immutable and checksummed, full records in the database). Every
ingestion run is monitored and tracked (`ingest.run`, `research-db loaded`, `coverage`, `congress-health`). Use the
BMAD process for software (spec first for anything M or larger). Do not use or trust Gemini/AGY output. Push code
to GitHub and merge our own PRs when CI is green. Keep the root disk free (it is small and holds the WAL); keep
data on the RAID volume; keep only one database backup. Explain results in plain language.

**Next steps, in order.**

0. **Folder and naming audit: done (2026-09-19)**, see `docs/layout-and-naming-audit-2026-09-19.md`.
   Fixed: tests no longer write into the real lake (autouse `DATA_ROOT` isolation), `lake.md` matches the lake
   and code, naming rules written in `conventions.md`. Needs the operator: move 109 test-fixture files out of the
   real `raw/` into `hold/`; repoint two legislators registry rows and drop the stray checkout `data-lake/`;
   untrack `.agent/` (Antigravity copy of the skills); commit or drop `docs/data-inventory-2026-09-19.md`.
   Debt found: FEC (20 GB) and 16 BILLSTATUS rows still point at `/mnt/storage`, so **FEC is not rebuildable from
   an empty `DATA_ROOT` yet** (the rebuild kit must close this); 96 stale `.lock` files; mixed verb and module names.
0b. **Order-independent identity and names (ADR-0005, accepted with changes; must precede the kit's verify step).**
   Rebuild proof found that people and geography names depend on which loader runs first, and that person identity
   does too (OpenStates matches by OCD id only, so loading legislators first would create up to ~722 duplicate
   people; live already has one, Marlin Stutzman, `b8b58549…` beside `67e9e162…`). Stories, in order: identity fix,
   lock and duplicate merge; assertion tables, precedence file, resolver, trigger; geography loaders (six writers,
   including ACS in `ingestion/census.py`); person loaders; backfill by rerunning loaders; kit verify. `full_name` shows the common name (operator, 2026-09-20). Stories 1 and 2 built.
1. **Rebuild kit** (proof done for Congress 108 bills: identical to live, idempotent, see `docs/rebuild-proof-2026-09-19.md`; spec written: `_bmad-output/specs/spec-rebuild-kit/SPEC.md`; includes OpenStates restore and promotion per AD-8, and FEC as the last phase; next: build phase 1). (operator condition for dropping `stage` duplicates, and for portability): one documented,
   tested command sequence that downloads and ingests every loaded source from an empty `DATA_ROOT`; then a small
   project skill `opendiscourse-rebuild` that points agents at it. Commands are the portable part; skills only guide.
2. Story 9.6 (proposed number): expand `inventory/sources.yaml` into the source catalog described in ADR-0004
   and audit the existing Connectors against it. Change class M: spec with `bmad-spec`, then build.
3. Votes Connector (the legislator-vote proof slice `v1-scope.md` requires before expanding horizontally): first
   verify the House Clerk and Senate XML formats and the `unitedstates/congress` vote task against the live
   sites; join on BioGuide (House), LIS (Senate; every senator since 2003 has one) and ICPSR (Voteview). Spec
   with `bmad-spec` first.
4. Parquet benchmark story (size): compare Postgres and Parquet for `stage.fec_row` and ACS; adopt only as a
   derived layer if it wins.
5. Then, one Connector each: GovInfo BILLS text and PLAW, Congress.gov amendment detail and committee
   reports, typed CBO estimates and committee reports (from the stored records), committee membership.
6. v1.1 order stays FEC, disclosures, elections, crime; the review's extra domains wait for the operator's ranking.
7. **Skills and MCP review (not yet read):** `docs/research/2026-09-19-chatgpt-skills-mcp-review.md`, supplied by the
   operator; evaluate which skills or MCP servers are worth adding to the project, record the decision in an ADR.

**To resume in a fresh session:** "Resume OpenDiscourse. Read `docs/PROJECT-STATE.md` (start at 'Sources review,
backup risk and branch cleanup')."

## Large tables and database sizing (measured 2026-09-19)

Nothing is partitioned. Disk is not the constraint (2.0 TB free of 2.9 TB); speed is.
Static loaded sources (ACS, CBP, TIGER, PEP, DHC) stay as they are: no rewrite, no wipe.
`fact.acs_bulk_estimate` 36 GB heap + 63 GB indexes (usage unknown: counters are empty),
`stage.fec_row` 66 GB + 8.6 GB, `stage.cbp_row` 19 GB, `fact.business_pattern` 5.9 GB +
6.2 GB, `stage.tiger_feature` 10 GB, `core.geography_boundary` 10 GB. Stage copies that
duplicate loaded data (cbp, tiger, acs, about 37 GB) are rebuildable but not worth wiping.

Two clusters share this 125 GB / 40-core host: PostgreSQL 16 on port 5432 (`mlb`,
`govdata`; already tuned: `shared_buffers` 40 GB, `maintenance_work_mem` 4 GB,
`work_mem` 128 MB, 10 autovacuum workers) and PostgreSQL 17 on port 5434
(`opendiscourse`, `openstates`; still on defaults: `shared_buffers` 128 MB,
`maintenance_work_mem` 64 MB, autovacuum scale factor 0.2). Memory settings belong to a
cluster, not a database. The 17 cluster's `pg_wal` is on `/` (122 GB free), so
`max_wal_size` is capped at 16 GB. Proposed values, a dry-run memory budget and an
apply/revert path are in `scripts/ops/tune_postgres_17.sh` (dry run by default; only ever
writes to the 17 cluster; needs sudo to apply; `shared_buffers` and `max_worker_processes`
need a restart, the rest a reload). Not applied yet. The budget shows the 16 cluster alone
can theoretically exceed RAM if all 10 autovacuum workers use 4 GB at once; a
`autovacuum_work_mem='1GB'` on the 16 cluster would cap that (reload only; not changed).

Design points for ADR-0003 (Story 9.1), before the next large load: partition new large
tables by their natural slice (cycle/year/congress) so reload-one-slice is drop and
attach; stage rows are keyed jsonb at about 600 bytes each, too wide for the remaining
FEC volume, so use a compact layout.

**FEC staging is not the pas2 pilot the progress register describes.** `stage.fec_row`
holds `pas2` all 13 cycles (5.6M rows), `oppexp` all 11 (18M), `oth` all 13 (40.9M; 2024
alone 18.7M) and `indiv` only 2000-2016 (39M); **`indiv` 2018, 2020, 2022, 2024 are not
staged.** All 50 FEC artifacts are `downloaded`, none `loaded`, and no ledger detail
exists, so this staging is unattributed (possibly written by reverted code). Treat as
unverified: Story 9.3 must count it, and it may be wiped and re-staged (operator policy).

## What is already on disk (measured 2026-09-19)

Two lakes. The warehouse's own (`~/workspace/data-lake/opendiscourse`, 131 GB;
`config.data_root`) holds Census and OpenStates raw files. The legacy lake
(`/mnt/storage/data-lake/government`, 692 GB) is referenced by `inventory/` as
`legacy_cache_unverified`: usable only after verification against official sources.

| Need | On disk | Missing |
|---|---|---|
| Legislators / BioGuide | `congress/congress-legislators/` current + `legislators-historical.yaml` | nothing: Story 3.1 can start now |
| Bills, amendments | `congress/congress-data/<N>/` (unitedstates/congress layout) for Congresses 93-113 (108: 10.7k files, 112: 12.3k, 113: 8.5k, likely partial); GovInfo BILLSTATUS cache 108-119 per inventory | 114-117 in that layout; 119th BILLSTATUS incomplete (2,831 XML) |
| Roll-call votes | only the 118th (`congress/congress/data/118/votes`) | **108-117 votes are not on disk** (`congress_historical/*/votes` are empty); fetch with `unitedstates/congress` (both chambers) |
| FEC | `fec_bulk_data/`: `indiv` 13 cycles, `oth` 13, `pas` 13, `oppexp` 11 | no `cm`/`cn`/`ccl` (candidate/committee masters) found there; needed to link money to candidates |

Bills and votes are loaded together: bills are the parent that votes and
sponsorships attach to. The earlier "start with the votes table" only meant which
table to benchmark for the load strategy (Story 9.1), not to load votes alone.
Story 9.3 must inventory the lake the same way it inventories the database and
official manifests, so "have it" vs "need it" is a report, not a guess.

## Live database reconciliation (done 2026-09-19)

The live `opendiscourse` DB was stamped `b8c2f1d4e390` (a revision from the
reverted OpenStates promote, #22) and was physically at `a4f8c2e9b176`: it also
lacked the Story 1.6 evidence checks and Story 1.7's `artifact_version`.
Operator approved the reconciliation. Done in one transaction after read-only
pre-checks (all reverted objects empty; no rows violated the 1.6 checks):
dropped `core.membership.ocd_id` and `membership_ocd_id_idx` (0 rows had a value),
restored `identity_exception_kind_check` to `kind = 'voter'` (0 `membership`
rows), stamped `a4f8c2e9b176`, then `init-db` applied `b1e5c8a3d942`,
`d9e4f1a7b632`, `a3c7e9b1d254`. Live head is now `a3c7e9b1d254`;
`ingest.artifact` still has 2,555 rows.

## Story 3.1 live load (done 2026-09-19)

`research-db load-legislators` at upstream commit `8a3c7e6987f8`: 12,770
legislators, 12,045 new people, 89,527 new identifiers, 0 conflicts, 0 possible
duplicate people. Pre-existing rows verified unchanged by fingerprint (9,841
identifiers, 726 people). Rerun created 0 rows and no new artifact versions.
People now 12,771 (12,770 with a BioGuide id; 1 baseline person has none).
Every new identifier carries `source_artifact_id` and `source_run_id`.
The first load stored the two artifact `local_path` values as relative paths
(bug, fixed in code: paths are now absolute like other loaders). Operator approved
correcting the two rows to absolute paths; done, checksums re-verified, and a rerun
from another working directory reused them (still 2 artifact versions, 0 rows
created). Files live under `data-lake/opendiscourse/raw/congress/legislators/`
in the repo checkout (gitignored), the same root the other loaders use.

## Data completion plan and estimates (2026-09-19; estimates, not measurements)

What "complete" means for v1 and where each piece stands. Compute is cheap; the calendar time is
building Connectors, verifying against official manifests, and Story 9.3's coverage report.

| Area | Have | Need | Rough effort |
|---|---|---|---|
| Bills, actions, sponsors, Congresses 108-119 | **Done (Story 9.5):** downloaded from GovInfo, verified against its manifests, loaded | member terms (`core.membership` is still empty) | n/a |
| Roll calls and member votes, 108-117 | only the 118th on disk and loaded (1,827 roll calls, 473K votes) | fetch both chambers via `unitedstates/congress` (about 20K small files, polite rate: hours), Connector, 9.1 harness | hours to download, about 5M member-vote rows |
| FEC | Legacy archives/staging exist but are not reproducible project evidence | Official 2024 pilot, typed-model benchmark, then approved available 2000–2024 family/cycle batches and reviewed identifier bridge | No capacity/throughput estimate is authoritative until the compact typed-model benchmark runs. |
| Epstein files | 794K files, 658 GB in `/mnt/storage/data-lake/government/epstein` (legacy, HOLD, inventory only) | its own spec first: sensitivity and access rules, no entity claims, phased (checksum registry, then text extraction, then search); HDD makes hashing 658 GB a multi-hour job | after the Congress core; needs operator decisions |

Downloads and loads can run in the background (`run_in_background`), one Connector at a time,
each passing the 9.1 harness, and only after the 17 cluster is restarted with the tuned settings.

## Next steps when resuming

1. **Committee membership Connector** wrapping `unitedstates/congress-legislators`
   YAML already in `DATA_ROOT/congress/legislators/` (`research-db sync-committee-membership`).
2. **CBO columns** from BILLSTATUS JSON already in the warehouse (no new download required;
   CBO XML index is extra). Then **Voteview ideology** CSVs in `DATA_ROOT/congress/voteview/`
   joined on ICPSR. FEC person join still gated. No website in this stretch.
3. Operator (optional, leftover from 2026-09-19): `sudo systemctl restart postgresql@17-main` if
   the tuned `shared_buffers` / `max_worker_processes` / `pg_stat_statements` are not yet live;
   then `CREATE EXTENSION pg_stat_statements` in `opendiscourse`.
4. Rerun `scripts/bench/benchmark_load_strategies.py` (about 8 minutes) and refresh the ADR-0003
   tables with the tuned-settings numbers.
5. Story 9.3 coverage comparator: built (see "Coverage report"); use it after every backfill.
6. Bills, actions, sponsors, and (9.5b) full records, summaries, laws, related bills, amendments: done. Member terms and posts: done (Story 3.3). Official House and Senate votes for 108-119: done (Stories 11.1 and 11.2). Next after the 11.3 live load: PLAW, amendment detail, then typing the CBO estimates and committee reports already in the record. Each through a Connector with the harness. Full source list: `docs/data-source-map.md`.
7. Remove the old fixed-path BILLSTATUS loaders listed under "Known debt" (move `coverage.py`'s `_bill_details` and the `congresshealth` check first).
8. Then: FRED/OpenStates redo (2.2, 2.3, 8.2), Treasury and FRED failures, FEC promotion.
9. Decide the `fact.acs_bulk_estimate` redesign (docs/performance-audit-2026-09-19.md) when Epics 5-6
   define real queries.

## Roadmap (also in `epics.md`, "Suggested next build")

1. Merge Story 1.7 (after the operator sees the review).
2. Story 9.1 load contract + harness, then 9.2 run ledger.
3. Story 3.1 BioGuide identity: **done and loaded live** (branch
   `feat/3-1-bioguide-identity`, spec `spec-3-1-bioguide-identity.md`); independent
   review fixes applied. Merged (#30).
3b. Story 3.2 politician-join gate: merged (#32). `person_join` gates on `fec.campaign_finance`,
   `disclosures.financial`, `elections.results`; all `blocked`. Identity is no longer
   the blocker: 1,532 people carry an FEC candidate id. Open: a reviewed join
   contract per source, and FEC cn/cm/ccl linkage files for committee-only rows.
   `research-db person-join-status` shows the gates.
3c. Story 9.2 run ledger: merged (#33) and applied live (2026-09-19): Alembic head
   `c8e2a4f6d915`, `person_join` gates synced to `catalog.dataset`. `research-db loaded`
   shows the legislators load (a rerun populated the ledger: 0 created, 12,770 people /
   97,319 identifiers already present; baseline rows re-verified unchanged). `ingest.run_target`
   + `ingest.loaded_coverage` view, `IngestionRun.record_target`, `code_version` = git SHA
   (`-dirty` for tracked edits) on every new run, `research-db loaded [--dataset]`.
   Only the legislators Connector records targets so far; migrate each loader as it is
   touched. The 286 existing runs stay unattributed (`code_version` NULL): not invented.
   Finding for 9.1: no table is partitioned; `fact.acs_bulk_estimate` 99 GB/281M rows,
   `stage.fec_row` 74 GB/102M, `stage.cbp_row` 22 GB. Reload-by-slice on those means big
   deletes and bloat unless new large tables are partitioned; ADR-0003 must decide.
4. Story 9.3 coverage comparator (merged); bills for Congresses 108-119 via the BILLSTATUS
   Connector, Story 9.5 (passes the 9.1 harness). Member terms (3.3) and official votes
   108-119 (11.1, 11.2) are loaded. Next ingest: GovInfo BILLS text.
5. Redo 2.2 -> 2.3 (FRED) and 8.2 (OpenStates); fix Treasury and FRED failures.
6. FEC promotion after 3.1.

## Working rules for any agent

- Use `uv run` / `just check-fast` / `just check-db` (serial, no `-n`). A change is
  not done until both pass. Independent review before the operator merges.
- New sources are Connectors. No `if/elif` in `cli.py`, `plans.py`, `registry.sync`.
- Read artifacts via `repositories/artifacts.py` (`ingest.current_artifact`).
- No name-matching people; federal joins use BioGuide.
- `dlt` writes `stage` only. Bound SQL parameters only. No secrets in git.
- Tests ship with the change, including failure, idempotency, resume, provenance.

## Open questions

- Storage grows with every changed refresh (all versions retained). Need a safe rule
  to prune superseded versions no `core`/`fact` row references.
- Are the large fact/stage tables partitioned by year/cycle? Decides how cheap
  "reload one Congress" is.
- Portability: `inventory/` hard-codes local paths (`/mnt/storage/data-lake/...`);
  move to config and add a one-command bootstrap for outside users.
- Vote "impact" needs a methodology before any scorecard (part of the CAP-9 spec).
- Verify Story 1.6 and the data written by reverted code before building on them.
