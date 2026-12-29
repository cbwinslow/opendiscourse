# Night work and open tasks

The operator asked for a task list to be worked through while they sleep, without waiting on long loads, with judgement calls recorded for review.
Work the first open item that is not blocked. Update this file in the same commit as the work.

Rules for the night: nothing on the "needs a yes" list in `TAKEOVER-PLAN.md`; no large disk reads while a backup, restore test or load runs; new sources must be
official government files (anything else is written up as a question); every loader ships with typed tables, tests, a field list, checks and a guide.

## Running by themselves (2026-12-25)

Since the server stopped at 09:20 UTC on 2026-12-25, the waiting loads run from lists that survive a restart. Each list runs one step at a time.
A step that finished or failed is not repeated, an interrupted one is, and one that was cut off three times is set aside.

| Unit | List and progress in `meta/queue/` | Doing |
|---|---|---|
| `od-queue@disk` | `disk.list`, `disk.log` | One-year Census areas (live for 2012-2024 on 2026-12-25), 2011 back to 2007 and their checks, Treasury trial, state legislature copy, censuses 2020, 2010, 2000, five-year areas 2024, 2023, 2021, donations. The restore test goes first once a backup newer than 2026-12-25 12:00 UTC exists and 400 GB is free |
| `od-queue@web` | `web.list`, `web.log` | Older bills and bill text |
| `od-queue@congress` | `congress.list`, `congress.log` | Presidential nominations, newest first, back to 1981 |
| `od-queue@bls` | `bls.list`, `bls.log` | Unemployment, a day's requests at a time |

Each step writes `meta/STEP.log`. Steps wait while less space is free than their list line asks for.
The void restore test of 2026-12-25 (container `od-restore-drill-2471163` and its folder, 227 GB) was deleted at 21:42 UTC with the operator's yes.

## Tasks

- [x] 1. Loaders for the national datasets that are downloaded but not loaded: poverty and income (SAIPE), health insurance (SAHIE), building permits,
      voting survey (CPS), government finances, house prices (FHFA), regional economy (BEA), population by age. *All written and checked on a trial database.*
- [x] 2. FRED: 78 more national series, full history. *State and county series come from the agency that publishes them, not FRED.*
- [ ] 3. Known gaps: 18,012 lobbying filings (*1999-2007 now match the Senate's count exactly; 2008 was 5 short through a date error, fixed*), bill text of the 108th Congress (*loaded: 2003 on 2026-12-23, 2004 on 2026-12-24*), runs marked "running" that ended long ago.
- [x] 4. Security warnings: `orjson` left with the unused packages. *`pillow` has no fixed version yet.*
- [x] 5. `check-data` in the daily monitor, slow checks weekly; award totals for 2008-2011 and 2021 as checks. *USAspending's search has no 2007.*
- [x] 6. A guide for every loaded dataset, and an index page that links them. *Ten guides added; example queries were run live. The last three followed later.*
- [x] 7. Donors page reads PostgreSQL and shows totals with and without memo rows. *Merge after the full load.*
- [x] 8. Loaders onto `files.py`: six moved (LODES, voting-age citizens, IRS districts, block assignments, award archives, column check). *The rest write archives, or read thousands of small XML files from one open archive, which the shared reader would reopen each time.*
- [ ] 9. New official sources, by value: county jobs and pay (QCEW, *written*), IRS migration and county income (*written*), FEC official election results (*written*), school districts (*written: finances 1987-2024*), finances of each government 1967-2012 (*written*).
- [ ] 9a. Presidential nominations (1981 on) and treaties (1949 on) from Congress.gov, linked to the Senate votes by number. *Loading since 12-25: complete from the 113th Congress (2013) on, going back to 1981.*
- [ ] 9c. Amendments of 1981-2002: none are held before the 108th Congress, although Congress.gov lists them back to the 97th. *Written and tested; loads after the older bills.*
- [ ] 9b. Unemployment by state, county, city and metro area (BLS LAUS). *Unblocked: the operator added a BLS key on 2026-12-25. Written on `feat/local-unemployment` and tried with real answers; the live load
      takes several days of requests and starts after the merge.*
- [ ] 10. After the restore test passes: record the three results and drop `stage.acs_pums_record` (approved 2026-12-23). *The 90 original survey files still equal their registered checksums (2026-12-25 11:50 UTC). Left: the restore test, and every raw file on Drive.* *The copied Census files: 2,173 read by 10:45 UTC on 2026-12-25; all equal their archive except 13 that are the website's refusal pages. Eleven of those have a good newer version, two tables were already marked failed.*

- [x] 11. A joined view of every county and year (`mart_county_year`), so a report on a place needs one query.
- [x] 12. The restore test fails when the restore is cut off; its exit code was ignored before.
- [ ] 13. The complete 2000, 2010 and 2020 censuses. *2010 and 2020: code merged ([pull request 304](https://github.com/cbwinslow/opendiscourse/pull/304)); 2020 loads after the donations, then 2010. On the trial database all 333 tables of 2010 loaded (188 million rows in 77 minutes, two of 53 file sets) and match their files; 87,500 figures for 6,000 areas equal Census's API, none differ. 2000: written ([pull request 305](https://github.com/cbwinslow/opendiscourse/pull/305)); 48,670 area codes equal the API's. All 286 tables loaded on the trial database; 1,985,537 figures equal the API's, and the 358 others are the urban and rural counts, which state files leave out. The site refuses one of its 2,122 files, which comes from the bundle instead.*
- [x] 18. Every state's area list goes through the loader's checks before the live load. *It found that the 2000 load would have stopped: one kind of area was missing from our rules, and Census's state files miscount parts of congressional districts. 2020 passes.*
- [ ] 16. State legislature data is five months old. *Approved 2026-12-25. The monthly job called a command that never existed; now it downloads, restores beside the old copy, compares and switches. The December file is downloaded. Left: restore it (`od-openstates-restore`, waits for the merge and calm disks), read the comparison, then switch and promote.*
- [x] 19. Four report views were in the code but not in the live database: `mart_amendment_votes`, `mart_county_year`, `mart_federal_contract_awards`, `mart_senate_executive_votes`. *Built 2026-12-25; a daily check (`report-views-built`) now names any view that is missing. `dbt` was absent from the main checkout's environment, so the next daily refresh could not have rebuilt its reports; installed again from the lock file.*
- [x] 21. Documentation: one index (`docs/README.md`), 27 finished handoffs, audits and older plans moved to `docs/archive/`, a front page without FRED and without a path of this server.
      *Tests now fail on a dead link, a document missing from the index, or a command that does not exist.*
- [ ] 20. National series from the agencies that publish them, in place of FRED (question 2, option b, approved 2026-12-25). *[Plan written](superpowers/specs/2026-12-25-national-series-from-publishers.md): the national accounts and the Federal Reserve Board come first; both offer complete files without a key.* *Live since 2026-12-25: the national accounts (12:35 UTC) and the Federal Reserve (12:51 UTC).*
      *Step 1 of 5 built 2026-12-25: all 17,364 series of the national accounts and fixed assets (4.1 million values, 1901-2026). Four series held from FRED equal BEA's in 2,256 of 2,266 values; the other ten are months BEA has revised since. Load it on the live database when the disks are calm. Next: the Federal Reserve Board: its lasting files are found and counted (18 releases, 15.1 million values), see the plan; the loader is written and tried in full on the test server. Treasury: merged 2026-12-26 ([ADR 0014](adr/0014-treasury-tables-as-published.md)) after a full trial of all 186 tables; the live load is queued (`treasury-load`). Then the Census indicators and the rest of BLS.*
  *BLS (prices, jobs, wages, injuries): 71 folders, 60.6 GB. One loader and one set of tables for all 66 surveys on branch `feat/bls-files` ([ADR 0016](adr/0016-bls-time-series-tables.md)). Trials: `~/workspace/od-trial-files/bls/trial-1.log` to `trial-4.log`; 63 of 66 surveys passed; `ca`, `ch` and `cs` are first loaded live. Next: pull request, live load, then merge `feat/bls-explorer` (search and charts for every series, written) and compare `la` with `fact.local_unemployment`.*
- [ ] 14. `core.geography` types the parts of states and counties as whole ones (8,106 rows). *Written on branch `feat/retire-old-dhc`: they get types of their own, and the older two-figure table goes once every figure of it is found in the complete tables. Merge after the 2020 load.*
- [ ] 22. Census area tables of every year. *One-year releases 2021-2025: merged ([pull request 319](https://github.com/cbwinslow/opendiscourse/pull/319)), live for 2021-2024 since 2026-12-25 13:35 UTC, 2025 to be downloaded. One-year 2009-2019: merged ([pull request 320](https://github.com/cbwinslow/opendiscourse/pull/320))
  after every table of the 11 years equalled its file; live load queued. One-year 2007-2008: merged ([pull request 322](https://github.com/cbwinslow/opendiscourse/pull/322)), queued. One-year 2005-2006: the Census website refuses 2006 and most of 2005. Five-year 2009-2020: reader written (`feat/area-tables-five-year-older`), real files being tried in the waiting list (`five-year-trial`: 50 tables of 2009, 2010, 2014, 2017, 2019 and 2020, and all of one-year 2008) (129 GB kept, roughly 300 GB in the database): approved by the operator on 2026-12-25, "once space allows", above the 100 GB per source rule. Conditions: the old tables `stage.acs_pums_record` and `fact.acs_bulk_estimate` are gone first (each after its own three proofs), one release is loaded and measured before the rest, and 300 GB stays free after every load.*
      *Trial, 2026-12-25 18:10 UTC: 2009, 2010, 2014, 2017 and 2019 equal their files. 2010 needed a fix (state files in no order in the archive), 2020 another: its place lists fill Census's own state code, which repeats the
      ordinary one in all 11,082 rows. With the fix 2020 passed too, and so did one-year 2008 (all 1,374 tables): the trial is complete. One-year 2019 is live since 18:39 UTC.*
- [x] 23. What is loaded has to be findable without SQL. *National series ([pull request 328](https://github.com/cbwinslow/opendiscourse/pull/328)) and Census survey figures
      ([pull request 329](https://github.com/cbwinslow/opendiscourse/pull/329)): one command, API routes and AI tools each. Pages: item 24.*
- [ ] 25. The 2020 census for the districts of the 118th and 119th Congress. *Merged ([pull request 332](https://github.com/cbwinslow/opendiscourse/pull/332)); both trials on all 52 files passed with every check. Left: the live loads, queued after the 2020 census. Written on `feat/census-new-districts`: the census reader takes the 104 extra files (about 2.5 GB for each Congress), and every figure of a state must equal the census itself.
      The trial with all 52 files of the 118th passed: 135,065,298 rows, every value equal, 82 minutes, 4.7 GB. The same trial for the 119th is running (`~/workspace/od-trial-files/cd/trial-119.log`).
      Live: `census-118` and `census-119` in the disk list, after `census-2020`. The 2020 redistricting file follows on branch `feat/census-redistricting` (voting districts; `load-decennial --year 2020 --redistricting`). After that the detailed race and tribe files (DHC-A, DHC-B).*
- [ ] 17. Precincts: *the block assignment files are not needed: the 2020 census blocks name their voting district themselves (checked in nine states; Hawaii names none, Maine part). The redistricting file (item 25) adds the districts as areas. What is missing is precinct election results; the known collections are not government sources, so that needs a yes.*
- [x] 24. Pages in the web explorer for national series and Census figures: a chart, a table, CSV, and the publisher's files. *Clicked through in a browser on the live data, wide and phone size, light and dark.*
- [x] 15. Every New York City bill: 200 of 11,622 were held. *Written and checked against the city's count; load it after the merge.*

## Decisions made without asking

**Google Drive (solved):** its sign-in was refused on 26 December, so that night's backup is not on Drive. The backups of 27 and 28 December are. Raw files downloaded since 25 December 21:12 UTC still have to be uploaded.
**State on 29 December, 14:00 UTC:** all donation cycles, the Treasury tables, the Census indicators, nominations, five-year 2021, all 66 labor surveys and the Federal Register are loaded. The restore test passed on 26 December.
The `disk` lane runs `openstates-switch` (December's state data is the active copy; every state is being promoted), then `marts-after-switch` (all summary tables again). The censuses of 2010 and the 2020 voting districts reload after it.
Waiting for a decision of the operator:
- `census-2000`: the nation's file and the states' files print different median ages in 418 area rows, in the tables `P013` and `P013A` to `P013I`. The other figures in all 39 parts are equal. The comparison is in `~/workspace/od-trial-files/census-diag/allparts.log`.
- People in the state data: OpenStates now gives one identity to people we hold as two or three records. The loader reports them and does not merge (`CLO-294`).
**ADR 0015:** files may go only after a finished, verified backup or an archive copy holds their rows. `docs/adr-0015-corrections` must be rewritten to that after pull request 333 merges.

| Decision | Why | Undo |
|---|---|---|
| December's state legislature copy is switched in and promoted after the labor load, then all summary tables are rebuilt | Approved on 25 December; the comparison found no problem (14,656 more bills, 20,489 more votes). One heavy job at a time | Rename the databases `openstates` and `openstates_previous_unattested` the other way round and promote again; the previous copy is kept |
| From the 2020 redistricting file only areas that the census lacks are stored; the rest is proved equal and left out | It repeats five census tables for every block; a second copy would cost space and give two answers to look after. The function names the census table to use instead | Remove the comparison of areas in `decennial_areas.py` and load again; the files are kept |
| Repeat the restore test on the night of 2026-12-26, with limits, although the server froze during the last one | Without a passed test no backup is proven and the old tables stay; the cause of the freeze is unknown. The test database gets 16 GB of memory and 6 processors, the server's state is written to `meta/drill-state.log` every 10 seconds, and each backup is tried once | `touch meta/queue/drill.hold` |
| The 2020 census for newer districts stands in the census tables, under its own product name and its own range of numbers | The tables are the same 249, so one function and one guide serve both; without a Congress every existing question keeps its answer | `load-decennial` again without them; downgrade migration `b6e2d9c4f173` removes them |
| The word search leaves out BLS surveys above 70,000 series unless they are named | All 190 million titles would take minutes, and projections crowded out prices | Default of `p_largest` in `fact.bls_search` |
| All BLS surveys share one set of tables, with the codes of a series in a list | 66 pairs of tables would need a migration each; a list keeps every code and one guide explains it | [ADR 0016](adr/0016-bls-time-series-tables.md): drop the tables, the files stay |
| The contact address is a setting of BLS alone, sent only to `download.bls.gov`, and redirects are not followed | A setting shared by all sources would hand the address to every publisher | Remove `BLS_CONTACT` from `.env` |
| Charts in the explorer are drawn by 170 lines of our own, not a chart package | One line over time is all they need; a package would add far more than that to a bundle everyone downloads | Replace `LineChart.tsx` |
| Five indexes for lookups by place or document, not one for each of the 143 foreign keys without | Every index costs space and slows loads; only these five serve a real, slow question | Downgrade migration `a9c3e6f1d742` |
| The free-space floor is 300 GB, or 15% of a disk under 2 TB | A fixed 300 GB kept anyone with a smaller disk from loading; this server keeps its 300 GB | Set `FREE_SPACE_FLOOR_GB` |
| A data check on missing data says `not loaded` instead of `passed`, and counts as a failure only when asked for by name | An empty test database passed 36 of 36 | Drop `needs` from `inventory/checks.yaml` and revision `f1b9d3e7a268` |
| Leave the publisher's test numbers (mobile homes, 2014) out of the view `fact.economic_indicator`, and keep them in the table | They are published, but they are not figures; the current program has the real ones | Remove the `WHERE` of the view |
| One typed table for each table the Treasury publishes, about 190 in a schema of their own | Their columns differ, and one long table or JSON would lose types and meaning ([ADR 0014](adr/0014-treasury-tables-as-published.md)) | Drop the schema `treasury`; the files are kept |
| Leave an amount empty where the Treasury prints `*` (less than $500 thousand), and say so in a column `marks` | As text, four debt tables could not be added up; a zero would be a figure the Treasury did not print | Put `text` for those columns in the loader and a migration |
| Take Federal Reserve series from the Board's own files, replaced one release at a time | Public domain, and nothing is reloaded that did not change | Drop the four tables; the files are kept |
| Merge the donations code before the area load instead of after | The area load had not started, so the code cannot change under it | Revert the merge |
| Remove `dlt` and `prefect` | No code used them, and they brought in the package with the critical warning | Revert #297 |
| Do not store files that repeat others (wide finance tables, state population files) | Every value was compared first; the files are kept | Load them with their own reader |
| Keep both the first and the revised finance totals of 2012-2015 | They differ, and reports published at the time used the first | Delete `edition = 'first'` |
| Use the ages the 2000-2010 population files add up to, not those of the layout document | With the document's ages no county adds up | `age_group` keeps the printed code |
| Leave seven FRED series out | Three are copyrighted; four come from the World Bank or OECD, which are not U.S. government sources | Add them to `inventory/core_fred_series.yaml` |
| Load yearly jobs and wages before the quarterly files | A quarter of the rows, and they answer most questions | Add a product for the quarterly files |
| Replace wrong state codes in a few IRS migration rows of 1994 and 2002 | Each file covers one state; the other rows name it, and more than five such rows stop the load | The files are kept |
| Keep both of two different lines the IRS printed for one county and group | Neither replaces the other (`part` = 1 and 2) | Filter `part = 1` |
| One wide table for county income, with the IRS's own column names and meanings as comments | 200 figures by 740,000 rows; one row per figure would be about 60 million rows | Unpivot in a view |
| Load election results although the roadmap keeps elections for Epic 7 | The rows are results, not people, and nothing is joined to members | Remove the roadmap row and the product |
| Keep misprinted FEC ids as printed instead of correcting them | A guess could point at another candidate | `fec_id_printed` lists them |
| Load the full 2020 census (14.2 GB of files) without asking | It is an official source below 100 GB, and the operator asked for the census work; it starts only after a trial with California | Empty the four `fact.decennial_` tables |
| Use the 2012 reissue of the 2010 census, not the files of 2011 | It has every table and area of the first files and more | Change the folder in `inventory/census_files.yaml` |
| Build the 2010 area codes, which Census does not print | All codes its API gave were equal; without them 2010 and 2020 cannot be joined | None: the printed parts are stored beside them |
| Retype the parts of states and counties, do not delete them | Deleting searches every table that points at an area, one of them with 281 million rows | Delete them after adding indexes |
| Take a file that Census's site refuses from Census's own bundle of that state | The refusal is for one file (Delaware, part 10) and not for our speed; the nine files compared are the same in both | `bundles` in `inventory/census_files.yaml` |
| For parts of the congressional districts of 2000, trust the national file over the state files | In the state files the parts add up to more people than the state has; in the national file all 1,300 add up | Remove `wrong_in_states` in `inventory/census_2000.yaml` |
| Write the census figures compressed at once, without a unique key on the compressed table | On one real table: 50 s instead of 77 s and 60 MB of disk log instead of 915 MB, same contents; the loader already proves every row. TimescaleDB calls this a newer feature | Set `direct` to false in `ingestion/decennial_areas.py` and reload |
| Test all 34 migration years, not one per file form | A review found that 1997 could not load; now each year was loaded and compared | None needed |
| Load nominations and treaties next | The Senate's votes already name them by number, so 3,450 votes gain their subject without any name matching | Drop the ten `core.nomination*` and `core.treaty*` tables |
| Load no more FRED series, the 78 added tonight included | The FRED Services terms (read 2026-12-24) do not allow its content in another database without written permission | Answer question 2, then `bootstrap fred-core` |
| Read the school finances of 2022 from the workbook | Census's text file stops after 1,729 of 14,105 systems | Remove the 2022 entry in `inventory/census_files.yaml` |
| Hold the school totals of 2007, 2019 and 2021 to Census's files, not its report | The two differ by 0.1% or less in a few states; the tables equal the files | Put the report's numbers back in the check |
| Keep the 1967-2012 finance archive apart from the yearly finance files | Census restated the archive on one classification and other numbers; mixing them would count governments twice | Drop the five `fact.finance_history*` tables |
| Store four school figures of 1991 under what they are, not under the guide's order | The guide's order would call lunch charges a corporation tax; 1990 and 1992 show what they are | Remove `MOVED` in `school_finance_early.py` |
| Load the federal survey of election offices (2008-2024) | It answers how each county runs elections, and it names offices, not people | Drop the three `fact.election_survey_*` tables |
| Keep only the newest estimate of the national accounts in the database | BEA publishes no other; the files kept from each download hold the older ones. FRED kept revisions | Load an older kept file |
| Give BEA's accounts their own four tables instead of tables shared by all publishers | Table lines, parent series and kinds of measure exist for BEA only; a view can join publishers later | Move the rows into shared tables |
| Keep corrected state files of that survey beside the national ones | Researchers may need what was first published | Filter `edition` |
| Count a backup's rows in the same frozen view as the dump | Counting later made a good backup look incomplete | Revert `backup_opendiscourse.sh` |
| Trust a survey office's own code before the second one printed in 2008 | They differ in ten rows, where the second takes a place with the same name | Swap the order in `_geography` |
| Plan the 2020 census instead of loading its national file tonight | That file has no tracts or blocks, so it could not be called complete | Load it from the kept file |
| Do not check free text and one 2018 question against the survey's code book | The publisher counts blanks and refusals there in its own way | Remove the exception in `inventory/checks.yaml` |
| Keep survey codes nobody explains (`-6666666`, `-8`) as printed, with the reason `unexplained` | As numbers they would spoil every sum; a guess at their meaning could be wrong | Change `answer` in `election_survey.py` |
| Leave Wisconsin's survey offices of 2016-2024 without a county | The county stands only in the office name, and a join by name needs measuring first | Add a measured rule |
| Do not relabel the partial areas in `core.geography` tonight | Many loaders read that table; it belongs with the full census | Task 14 |
| Give unemployment a typed table of its own, one row per area and month, instead of `fact.measurement` | It keeps the yearly averages and the notes, joins to counties by code, and needs a quarter of the rows | Drop the three `fact.local_unemployment*` tables; the answers are kept |
| Ask BLS about every place on the Census list | Its own list of areas refuses programs; this way every missing area is a recorded answer, for about 760 requests more | Limit `candidates` in `ingestion/local_unemployment.py` |
| Keep Connecticut's area links in the dataset of the district files | Same publisher and kind of file; `metadata->>'family'` tells them apart | Delete the rows of that family |
| Remove the trial database of 24-25 December | It was the largest writer on the system drive. Its trial loads can no longer be looked at, but the loaders repeat them | None; `just test-db` starts a new one |
| Let the test database lose data in a crash | It holds nothing worth keeping, and writes far less | Remove the three settings in `justfile` |

- **2020 census layout:** one row per area and table, compressed (ADR 0012). Measured on one state only. To undo: reload from the kept files.

## Results of the night

- **Census area tables of 2022 are complete and checked:** 1,182 tables, 384 million rows, 20 GB (131 before compression), 4 hours 50 minutes. Releases 2021, 2023 and 2024 were approved 2026-12-25 and are queued.
- **Election results 2002-2024 and county migration 1991-2024 are live** and pass their checks. The first donation cycle (1980, 308,696 rows) is live; the others follow by themselves.

- **Checked on a trial database, not yet in the live one:** nominations and treaties, school finances 1987-2024, the finance archive since 1967,
  the election survey 2008-2024 and the county view. The complete tests pass: 1,330 fast and 613 with a database.
- **A review found that a fifth of the 2016 survey answers were stored as text** (`0.` instead of `0`). The "every value matches" test missed it, because it compared the loader with its own
  reader. Fixed, and a check that reads the stored rows now looks for it.
- **Loading from local copies hid a second fault:** the real download command refused the 2008 and 2010 surveys. All nine years have since been loaded through the real command.
- **GitHub often has no Mac machine free**, which holds up every merge. Suggestion: run the Mac test only on `main` or once a night.

## Questions for the operator

On 2026-12-25 the operator wrote "if you just need permissions go ahead i approve". Read as a yes to question 3, to the area releases of 2021, 2023 and 2024, and to option (b) of question 2.
Not read as covering restarts, deletions, money, new accounts or non-government sources. Question 1 stays open: only the operator can register.

Also on 2026-12-25: the 2,317 loose Census tables of 2021-2024 (119 GB) repeat the four kept archives. Asked whether to delete them if a byte check proves them identical, the operator answered "Yes, once proven".
The unit `od-acs-copies-remove` does it after the check, and only when the four archives are on Google Drive with the same checksum. A file that is not identical stays. Result in `meta/acs-copies-remove.log`; each removed
file is noted in the registry as `copy_removed` with the archive and member that hold the same bytes.

1. **Answered 2026-12-25: the operator added a BLS key.**
2. **May the project keep FRED series?** The FRED Services terms (https://fred.stlouisfed.org/legal/) say its content may not be "incorporated in any other database or compilation" without prior written
   permission, and may not be used to develop or train AI. The API's own terms (https://fred.stlouisfed.org/docs/api/terms_of_use.html) allow applications but ask for a notice that the project does not show.
   Options: (a) ask the Bank for permission; (b) take the same series from the agencies that publish them (BLS, BEA, Census, Treasury, Federal Reserve Board) and drop FRED; (c) keep the national series for
   private use only. Recommended: (b), and (a) for what no agency publishes in bulk. Nothing already loaded was removed.
3. **May the state legislature data be brought up to date?** It comes from the July 2026 copy, so state bills stop around the end of June. OpenStates has published a new copy every month since; the
   newest is of 1 December (10.9 GB). The monthly job skips the download, and loading a new copy means replacing the separate `openstates` database. Recommended: yes. Download it, restore it beside
   the old one, compare, then switch, and let the job do that each month.
