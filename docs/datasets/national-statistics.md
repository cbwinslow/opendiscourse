# National statistics for places

Official datasets that describe the nation, states, counties, governments, school districts, ZIP areas and census tracts. They share one loader and
sit next to votes, awards and survey data through the same FIPS codes. Each covers the whole nation and every year published, except the gaps named below.

| Product (`load-statistics` name) | Years | Tables | One row is |
|---|---|---|---|
| Poverty and income, SAIPE (`poverty_and_income`) | 1993, 1995-2025 | `fact.poverty_estimate` | a county or state in a year |
| | | `fact.poverty_school_district` | a school district in a year |
| Health insurance, SAHIE (`health_insurance`) | 2005-2024 | `fact.health_insurance_estimate` | a county or state, year, and group by age, race, sex and income |
| Building permits (`building_permits`) | 1980-2025 | `fact.building_permit` | a state, county (from 1990) or permit office in a year |
| House prices, FHFA (`house_prices`) | 1975-2025 | `fact.house_price_year` | an area in a year: tract, ZIP5, ZIP3, county, metro area, state, nation |
| | 1975-2026 | `fact.house_price_period` | a large area in a month or quarter, per kind of index |
| Regional accounts, BEA (`regional_economy`) | 1929-2025 | `fact.regional_economy_value` | a line of a BEA table for an area and year (a view) |
| National accounts, BEA (`national_accounts`) | 1901-2026 | `fact.national_account` | a national series in a year, quarter or month, with its description (a view) |
| | | `fact.national_account_line`, `fact.national_account_table` | the lines of the printed tables a series is on; the title of a table |
| Federal Reserve Board releases (`federal_reserve`) | 1919-2026 | `fact.federal_reserve` | a series on a day or in a week, month, quarter or year, with its description (a view) |
| | | `fact.federal_reserve_attribute`, `fact.federal_reserve_group` | what sets a series apart (maturity, holder, sector), in words; the groups of a release |
| Economic indicators, Census (`economic_indicators`) | 1956-2026 | `fact.economic_indicator` | a figure of one of 21 programs (retail sales, trade, housing, factory orders, state taxes, new businesses) in a month or quarter, with its words (a view) |
| | | `fact.economic_indicator_program`, `fact.economic_indicator_code` | a program with its notes; what its codes mean |
| Government finances (`government_finances`) | 1992-2024, except 2004 (in the 2005 folder) | `fact.government_finance_item` | an amount for one government, item and year (none for 1993, 1994 and 2007-2011) |
| | | `fact.government_finance_total` | the published total of a state, level of government and item |
| | | `fact.government_finance_unit` | a government in the directory of a year |
| | 1992, 1997, 2002 | `fact.government_finance_county` | an item for all governments in a county area |
| Finances of each government, archive (`government_finances_history`) | 1967, 1970-2012 | `fact.finance_history` | a government and fiscal year: who it is, revenue and totals |
| | | `fact.finance_history_functions`, `fact.finance_history_debt` | the same government and year: spending by function; more spending, debt and holdings |
| | | `fact.finance_history_government`, `fact.finance_history_id_change` | a government of the archive; an earlier number of a government |
| Population (`county_population_by_age`) | 2000-2025 | `fact.county_population_group` | a county, date and five-year age group, with columns by sex, race and Hispanic origin |
| | 2010-2025 | `fact.county_population_age_sex` | a county and date, with columns for age groups by sex, and median age |
| | 2020-2025 | `fact.county_population_single_age` | a county, date and year of age |
| Voting survey (`voting_survey`) | even years 2010-2024 | `fact.cps_voting_person` | a surveyed person: whether they registered and voted, and about 390 more answers |
| | 2014, 2016, 2022, 2024 | `fact.cps_voting_weight` | the 161 weights of that person, for margins of error |
| Jobs and wages, BLS QCEW (`jobs_and_wages`) | 1990-2025 | `fact.jobs_and_wages` | an area, industry and kind of owner in a year (a view) |
| | current | `fact.jobs_and_wages_code` | what an area, industry, ownership, level or size code means |
| Income on tax returns, IRS (`county_income`) | 1989-2023 | `fact.county_income` | a county or state, tax year and class of income, with up to 163 figures |
| School finances, Census (`school_finances`) | 1992-2024 | `fact.school_finance` | a public school system and fiscal year, with up to 172 figures |
| | 1999-2024 | `fact.school_finance_flag` | the figures of that system that the state did not simply report, by kind |
| (loaded with `government_finances_history`) | 1987-1991 | `fact.school_finance_early` | a school system or public college and fiscal year, with up to 102 figures |
| Medicaid's new adult group, CMS (`medicaid_new_adult_group`) | 2014-2025 | `fact.medicaid_new_adult_enrollment` | a state and month: people in Medicaid and in the group that Public Law 111-148 added |
| | | `fact.medicaid_new_adult_spending` | a state and quarter: dollars for the same groups, in all and by the federal government |
| | | `fact.medicaid_new_adult_start` | a state: the first month it reports people in the group (a view, worked out by us) |
| Election offices, EAC survey (`election_survey`) | even years 2008-2024 | `fact.election_survey_answer` | an election office and question: a number, a reason for having none, or text |
| | | `fact.election_survey_area`, `fact.election_survey_item` | an office in one file; what a question was in that year |
| Migration, IRS (`county_migration`) | 1991-2024 | `fact.county_migration` | moves from tax returns between a county and another county or group, by direction and year |

- **Load:** `research-db load-statistics building_permits --year 2025`. It downloads the files when none are kept, compares every stored value with them, and saves the
  year only if all match. House prices and regional accounts have one release, `--year 2026`, that holds every year. Population has three: `2010`, `2020` and `2025`.
- **Medicaid's new adult group:** no number means not reported; where the file prints N/A (the state has not expanded), `not_applicable` names the column. The national rows are in
  tables that end in `_nation`, and CMS prints none for October 2016 to September 2017. Corrections of earlier quarters can make spending negative.
- **Newer files:** add `--refresh`. A new release replaces the old rows in one step.
- **Source of a row:** `file_no` points to `fact.statistics_file`, which names the kept file; `source_line` is the line in it.
- **Checks:** `statistics-years-complete`, `statistics-match-files`, `permits-add-up`, `government-finances-add-up`, `population-ages-add-up`, `voting-survey-turnout`, `migration-both-ways`, `county-income-adds-up`, `school-finances-match-published-totals`, `election-survey-matches-code-book` and `jobs-and-wages-add-up` in `inventory/checks.yaml`.

## All of it for one county
`mart.mart_county_year` puts the main figures of these sources next to each other, one row per county and year since 1969. Ask for a county or a year; the whole view takes minutes.
- **An empty figure is not a zero:** the source has none for that county and year. Dollars are not adjusted for inflation.
- `population` is the newest Census series that covers the year (`population_series` names it), from 2000. `bea_population` goes back to 1969 and is what income per person uses.
- Uninsured people are those under 65. `people_net` is moves in tax returns, so people who file no return are missing; its year is the second of the two filing years, and `tax_returns` is a tax year.
- `unemployment_rate` is the average of the year from BLS, since 1990 ([more on it](economy.md)).
- Connecticut's figures move from counties to planning regions in different years for different sources; its unemployment is only on the regions. BEA joins some Virginia counties and cities under codes from `51901`.

```sql
SELECT year, population, personal_income_per_person, poor_pct, uninsured_under_65_pct, avg_annual_pay, homes_permitted, unemployment_rate, people_net
FROM mart.mart_county_year WHERE county_geoid = '48453' ORDER BY year;
```

**School finance study mart:** `mart.mart_school_district_finance_year` joins Census F-33 finance to SAIPE child poverty with per-pupil metrics and `poverty_match_status`. Keep unmatched rows and filter on the status; 1993–1994 are samples, and `system_id` changes after 2022, so follow a system by `nces_id`.

## Joins
County: `state_fips || county_fips` equals the five-digit code used elsewhere; `county_fips = '000'` is the state, and `state_fips = '00'` in the poverty table is the nation.
House prices use `area_code`: 11 digits for a tract, 5 for a county, and a two-digit state code at level `cbsa` for the part of a state outside metro areas.
BEA uses `geo_fips` (`01000` is Alabama, `00000` the nation) and its own codes for some Virginia counties joined with independent cities.
Jobs and wages use `area_fips`: a county code, `01000` for a state, `C` and four digits for a metro area, `US000` for the nation.
School finances use `nces_id`, which is the code of the district's boundary (`core.geography`, type `school_district_combined`) and `state_fips || district_id` in `fact.poverty_school_district`.
The election survey uses `county_fips`. In New England, and in Wisconsin since 2012, offices are towns, so a county has many; `local_code` is the town.
**Wisconsin has no `county_fips` from 2016 on** (about 1,850 offices a year): its codes name only the town, so a join by county leaves the state out. The county stands in most office names.
**Use the boundaries of the row's own year.** Connecticut's counties became planning regions in 2022.

## Traps
- **Permit values:** state rows are in thousands of dollars, county and place rows in dollars.
- **Permits:** the plain columns include estimates for offices that did not report; `_reported` columns do not. State rows also hold totals: `state_fips` is `R1`-`R4` for regions, `D1`-`D9` for divisions and `US` for the nation. Leave them out before adding up states.
- **Metro codes in permits:** `msa_or_cmsa` holds an ordinary metro area or a consolidated one, as printed; `cbsa` and `csa` replace it from 2003.
- **Puerto Rico 2022:** Census printed its state row in dollars, not thousands. The row is stored as printed.
- **Territories in permits:** through 2021 the state code is `43` for Puerto Rico and `52` for the Virgin Islands; from 2022 the usual `72` and `78`. The `US` line leaves them out.
- **Health insurance:** filter all four categories. `0` means everyone: `agecat = 0` (under 65), `racecat = 0`, `sexcat = 0`, `iprcat = 0`. The income groups overlap.
  The year 2013 has two versions, `Original` and `Updated`. 2005 prints `people_all_incomes` instead of `people`.
- **Poverty and health figures are estimates.** Use the bounds or margins (90 percent) before calling two places different.
- **House prices:** an index, not a price. Compare changes of one area, never the levels of two areas.
- **BEA:** a missing value has the publisher's mark in `note`: `(D)` withheld to protect a business, `(NA)` not available.
- **National accounts:** `value` is as printed, mostly millions of dollars; `amount` is in single dollars or persons. Quarterly and monthly dollar figures are yearly rates (a quarter's GDP is
  not a quarter of a year's), except where `metric` says "Period Rate". `metric` separates current dollars, dollars without inflation ("Chained Dollars"), and price and quantity indexes.
- **National accounts are revised every month** and only the newest estimate is held: a chart made last month can differ in its latest quarters. Always filter `frequency`.
- **Government finances are in thousands of dollars.** `item_code` titles are in `fact.government_finance_code`; the meaning of some codes changed in 2005.
- **Only years ending in 2 or 7 cover every government.** Other years are a sample: use `fact.government_finance_total` for a state, never a sum of its governments.
- **Government numbers changed in 2017**, and their first two digits changed from Census's own state numbers to FIPS. Do not follow a government across 2017 by number; use `state_fips`.
- **Finance totals come in editions:** `edition = ''` is the newest. 2012-2015 also keep the first one as `'first'`. Filter on it. `level_code` 1 is state and local together, 2 state, 3 local.
- **`data_year` can be older than `year`:** Census reused an earlier answer. It is empty where the file does not give a year.
- **Population:** `age_from` is empty in the row for all ages. Leave that row out before adding up ages. The races "alone" add up to the total; "in combination" columns overlap.
- **Population dates repeat:** 2010 and 2020 are in two series with different numbers. Filter on `series_end`, and on `estimate_kind` for April 1 (`census`, `base` or `estimate`).
- **Ages in 2000-2010:** group 0 is under one year and group 1 is ages 1-4. Census's layout document says otherwise, but the files add up only this way; `age_from` and `age_to` are right.
- **Puerto Rico** has population by age and sex, not by race.
- **Voting survey: always add up `pwsswgt`, never count rows.** `pes1 = 1` means voted, `pes2 = 1` registered but did not vote. Codes below zero mean not asked, refused or no answer;
  Census leaves them in the base of its turnout rate. The base is citizens aged 18 and over: `prcitshp BETWEEN 1 AND 4` and `prtage >= 18` (`peage` in 2010).
- **What people say is not what they did.** More people report voting than votes were counted. The survey covers people at home: no prisons or barracks. It has states, not districts.
- **Column names are the publisher's**, listed with their positions in `inventory/cps_voting_layout.csv`. Parents' and earnings columns were renamed in 2020 and 2022.
  `prsjmj` and `prinusyr` replace the misprints `PRSJMS` (2022) and `PRINUYER` (2024).
- **Weights in `cps_voting_weight` are in ten-thousandths**: divide by 10,000. `weights[1]` is the full weight.
- **Jobs and wages overlap: always filter `agglvl_code`.** `70` is the county total and `50` the state total; `74`-`78` split a county by ever finer industries. `own_code` `0` is everyone,
  `1` federal, `2` state and `3` local government, `5` private. Titles are in `fact.jobs_and_wages_code`.
- **Withheld is not zero.** BLS prints 0 where a figure would reveal an employer (`disclosure_code = 'N'`, most small industries). `fact.jobs_and_wages` shows NULL;
  `fact.jobs_and_wages_year` keeps the printed zero. In early years taxable wages and contributions are printed as 0 for everyone.
- **The national line leaves out Puerto Rico and the Virgin Islands.** Some jobs have no known county: they are in codes ending in `999`.
- **County income: choose one `agi_class`.** `0` is every return; the others split it by income. The classes changed in 2012, so use `agi_from` and `agi_below` (dollars), not the number.
  Classes exist only since 2010. `county_fips = '000'` is the state.
- **County income column names are the publisher's:** `n00200` counts returns with wages, `a00200` is their amount in thousands of dollars. `\d+ fact.county_income` shows every meaning, and
  `inventory/irs_county_income_columns.csv` also the years. `n1` is returns, `n2` people (exemptions before 2018), `a00100` adjusted gross income.
- **County income before 2010** has six figures. Its interest is in `interest_all`, which includes tax-exempt interest; `a00300` does not.
- **Withheld county figures** are empty before 2010 and were added to a neighbouring county. From 2010 they moved to another class (`0.0001` in 2010 and 2011) or were left out (`0`).
- **`n10971` changes meaning:** the first round of pandemic payments in 2020, the third in 2021.
- **School finances are in thousands of dollars; `v33` is the number of pupils.** The year is the fiscal year: 2024 is the school year 2023-24. `\d+ fact.school_finance` shows every meaning, and
  `inventory/school_finance_columns.csv` also the years. Program names follow the newest guide, so `c14` is Title I also when it was called Chapter 1.
- **School systems are not only districts.** `government_type` is `5` for an independent system and `0`-`3` for one run by a state, county, city or township. `school_level` `01` is elementary, `02` secondary, `03` both, `04` college, `05` vocational or special, `06` no schools of its own, `07` a service agency. Agencies and
  districts pay each other, so adding up total revenue, local revenue or total spending counts some money twice; federal and state revenue do not have this problem.
- **Census's school files and its report differ slightly in three years.** Federal and state revenue of all systems equal table 1 of the yearly report
  for 2002-2024, except 2007 (mostly Illinois), 2019 (Montana, South Carolina) and 2021 (Mississippi, Kansas, Colorado, Indiana). The gap is 0.1% of a
  national total or less; the tables hold what the files say.
- **Do not follow a school system by `system_id` across 2022**, when Census changed its numbers. Use `nces_id`; a few systems have a placeholder (`09D0001`) or none. Rivendell, on a state line, is counted in Vermont but lies in New Hampshire.
- **The finance archive and the yearly files are two versions of the same surveys.** Use `fact.finance_history` to follow one government over time: Census
  put all years on one classification and one number per government. Use `fact.government_finance_item` from 2013 on. Never add the two together. The archive's
  nine-digit `government_id` is not the longer number of the yearly files, and no join between them has been tested.
- **Archive figures:** thousands of dollars; join the three tables on `government_id` and `year`. Each column's comment gives the publisher's code and meaning.
  Many columns are totals of others. Only 1972, 1977 and so on to 2012 cover every government; 1967 and the other years are a sample, in some years with extra
  governments (`weight` 0). `weight` must not be used to estimate totals. For school districts `population` is pupils, for special districts it is a code for their function.
- **Archive codes:** `BB` means the source field was blank. `data_year` is `DD` for data the government gave, `II` for imputed, `CC` for data of the previous census,
  `NN` for not available; from 1997 a year with `R` was reported and one with `G`, `P` or `Q` imputed. `imputed` = 1 (from 2002)
  means every figure was estimated. `zero_data` = 1 marks 44,746 records in which every figure is 0. Before 1977 highway spending is all under regular highways.
- **School finances of 1987-1991** (`fact.school_finance_early`) use other codes than 1992 on, and include public colleges (`school_level` = '04'), so filter those out
  before comparing with `fact.school_finance`. All systems are there in 1987 and 1990; the guides name 15 states with only a sample in 1988 and 1989, and 1991 is a sample.
  The codes `sample_weight` and `weight_code` are kept as printed. Many figures are parts of others, as the column comments say; in 1987 the parts are often a few thousand off.
- **1991 is not in the order its guide gives.** The places for tax relief, sales tax, income tax and corporation tax hold sales tax, income tax, other taxes and lunch
  charges: the same systems have those figures in 1990 and 1992. We store them under what they are. Census's own workbook has the wrong headings. Twelve
  figures, such as direct state revenue (`c23`), are zero for everyone that year and stored as missing.
- **School flags:** `S` another source (through 2006: state payments added), `A` adjusted by an analyst, `I` imputed, `M` missing, `N` not applicable. **A missing figure is mostly printed as 0** (44 lines of 2004 print a point, stored as empty), so check for `M` before reading a zero.
  Census does not explain `P` (1999, some New York cities) and `O` (2006).
- **Election survey: look the question up for each year.** The same code can ask something else: `C1a` is civilian absentee ballots sent in 2014 and mail ballots sent
  in 2024. `fact.election_survey_item` has the wording. It is empty for 2008 and for sections C to F of 2010 and 2012, for which we found no code book.
- **Election survey: missing is not zero.** `reason` says `not_available`, `not_applicable`, `skipped`, or `unexplained` for about 40 odd codes such as `-6666666` in 2016; a blank cell has no row. Many offices leave questions out, so give
  the number of offices behind every sum. `edition` 2 is a file a state sent later: use it in place of edition 1 for Illinois and Texas (section A) in 2010.
  Illinois's own file of 2008 needs more work: its offices have names but no codes, and its questions are `IL_01` to `IL_101`, whose titles carry the usual code, such as "(A5)". Kentucky's of 2008 holds only the sum of its counties.
- **Election survey, 2012:** in section A the names of 736 towns in Maine and New Hampshire are shifted by a line. The codes are right: by code the figures fit 2010
  and 2014, by name they do not. Take names from another `part`.
- **Migration: `year` is the second of two filing years**, and `direction` says whether `other_*` is where people came from (`in`) or went to (`out`). A return is about a household; `people` counts its exemptions.
- **Migration rows overlap: always filter `other_state_fips`.** `01`-`56` are counties, and the county itself means people who stayed. Other codes are groups:
  from 1996 `96 000` all movers, `97 000` within the U.S., `97 001` same state, `97 003` other states, `98 000` abroad, `57` foreign, `58` and `59` flows too small to list.
  Through 1995 `00 001` is all movers, `63 050` people who stayed, and `63 010`-`63 030` the small flows.
- **Migration: small flows are withheld** (`withheld = true`, figures empty). The limit rose after 2013, so later years list fewer pairs. Do not read a missing pair as no moves.
- **Migration income** is in thousands of dollars and is missing for 1991 and 1992. `part = 2` marks a second, different line for the same group in 2012 and 2013; add both.
- **Economic indicators:** the older mobile-home program (`MHS`, 1980-2013) carries test numbers of the publisher for 2014 (343434, 232323, 555555). The table keeps them as published; the view
  `fact.economic_indicator` leaves 2014 out, and `MHS2` has the real figures. An advance program (`MARTS`, `M3ADV`, ...) is an early estimate of the full one: do not add the two.
  The Census Bureau asks that products name it and the program, and do not change the precision of the values.

## Known gaps
- **National accounts:** BEA's industry, international and satellite accounts are not loaded, nor are earlier estimates of a period.
- County income: two state totals of 2001 have a word in place of a figure (returns of Massachusetts, interest of Kentucky). The 1989 file numbers California 90; it is stored as `06`. In 14 states and years the published counties do not add up to the state, by up to 14 percent
  (New Mexico and Idaho, 2011); the check `county-income-adds-up` lists them. Use the state's own line for a state.
- School finances: 1993 is a sample in nine states and 1994 in seven, with `weight`; California 1994 is incomplete and has no weights. Census's text file of 2022 stops after 1,729 of 14,105 systems, so the
  workbook is loaded instead. In 102 systems of 2000 the three kinds of revenue do not add up to the total, as published.
- Migration: the state-to-state files and the files by age and income are not loaded. For 2004 the archive has no national rows, and in 2015 the two directions differ in 95 of 36,000 pairs.
- Jobs and wages: the quarterly files (jobs by month) and the 1975-2000 files with older industry codes are not loaded.
- Voting survey: files before 2010 are not in the publisher's folder we use. The 2010 civic engagement questions, a second survey of the same people, are kept but not loaded.
- Government finances: no file of each government for 1993, 1994 and 2007-2011 in these folders. `fact.finance_history` has those years in the archive's own version.
- Chugach and Copper River, Alaska, have no 2010 census count by age: the areas did not exist. Census prints `X`; the value is empty.
- Census publishes no poverty file for 1994, only states for 1996, and no school districts for 1993, 1996 and 1998.
- Census's server refused downloads of poverty 1997, 2006 and 2008 in December 2026, so they are not loaded yet.
- The 1993 median incomes of Kalawao County, Hawaii, and Yellowstone National Park, Montana, differ between two Census files; the state's own file is kept.
- 2014 and 2015 county permits list four Alaska areas and St. Mary's County, Maryland, twice under two names; one is kept.

## Examples
```sql
-- Reported turnout of adult citizens by state, 2024
SELECT s.gestfips, round(100 * sum(pwsswgt) FILTER (WHERE pes1 = 1) / sum(pwsswgt), 1) AS voted_pct
FROM fact.cps_voting_person s WHERE year = 2024 AND prtage >= 18 AND prcitshp BETWEEN 1 AND 4 GROUP BY 1 ORDER BY 2 DESC;

-- Children in poverty and people without insurance, by county, 2024
SELECT p.name, p.postal, p.poor_0_17_pct, h.uninsured_pct
FROM fact.poverty_estimate p JOIN fact.health_insurance_estimate h USING (year, state_fips, county_fips)
WHERE p.year = 2024 AND p.county_fips <> '000' AND (h.agecat, h.racecat, h.sexcat, h.iprcat) = (0, 0, 0, 0)
ORDER BY 3 DESC NULLS LAST LIMIT 10;

-- Counties where the federal government pays the largest share of wages, 2024
SELECT c.title, round(100.0 * f.total_annual_wages / t.total_annual_wages, 1) AS federal_pct
FROM fact.jobs_and_wages f JOIN fact.jobs_and_wages t USING (year, area_fips) JOIN fact.jobs_and_wages_code c ON c.kind = 'area' AND c.code = t.area_fips
WHERE t.year = 2024 AND t.agglvl_code = '70' AND f.agglvl_code = '71' AND f.own_code = '1' ORDER BY 2 DESC NULLS LAST LIMIT 10;

-- Share of returns with the Earned Income Credit, by county, 2023
SELECT name, postal, round(100 * n59660 / n1, 1) AS pct FROM fact.county_income
WHERE year = 2023 AND agi_class = 0 AND county_fips <> '000' AND n1 > 0 ORDER BY 3 DESC LIMIT 10;

-- Where new residents of Travis County, Texas, came from, 2024
SELECT name, postal, returns, people, income_thousands FROM fact.county_migration
WHERE state_fips = '48' AND county_fips = '453' AND year = 2024 AND direction = 'in' AND other_state_fips <= '56'
  AND (other_state_fips, other_county_fips) <> (state_fips, county_fips) ORDER BY returns DESC NULLS LAST LIMIT 10;

-- Spending per pupil next to child poverty, by school district, 2024
SELECT s.name, s.state_fips, round(1000.0 * s.tcurelsc / s.v33) AS spent_per_pupil, round(100.0 * p.poor_children_5_17 / nullif(p.children_5_17, 0), 1) AS poor_pct
FROM fact.school_finance s JOIN fact.poverty_school_district p ON p.year = s.year AND p.state_fips || p.district_id = s.nces_id
WHERE s.year = 2024 AND s.v33 >= 10000 ORDER BY 4 DESC NULLS LAST LIMIT 10;

-- Counties that rejected the largest share of returned mail ballots, 2024 (look up C1b and C9a first: codes change)
-- An odd figure can be a reporting error: check the office's other answers. Before 2016 an office has a row for each
-- section, so `office` keeps one; it avoids section A, whose names are shifted in 2012.
SELECT item, title FROM fact.election_survey_item WHERE year = 2024 AND item IN ('C1b', 'C9a');
WITH office AS (SELECT DISTINCT ON (year, edition, area, copy) * FROM fact.election_survey_area WHERE year = 2024 ORDER BY year, edition, area, copy, (part = 'A'), part)
SELECT o.name, o.state, r.value AS rejected, b.value AS returned, round(100 * r.value / b.value, 1) AS pct
FROM fact.election_survey_answer r JOIN fact.election_survey_answer b USING (year, edition, area, copy) JOIN office o USING (year, edition, area, copy)
WHERE r.item = 'C9a' AND b.item = 'C1b' AND b.value >= 5000 ORDER BY 5 DESC NULLS LAST LIMIT 10;

-- Inflation as the Federal Reserve measures it: consumer prices without food and energy, against a year earlier
SELECT period_start, round(100 * (value / lag(value, 12) OVER (ORDER BY period_start) - 1), 1) AS pct
FROM fact.national_account WHERE series_code = 'DPCCRG' AND frequency = 'M' ORDER BY 1 DESC LIMIT 12;

-- Without SQL: `research-db series "10-year treasury"` finds a series of BEA, the Federal Reserve, the Bureau of Labor Statistics or the Census indicators, and `research-db series ID --csv` prints its values.
-- Find a Federal Reserve series by its words, then read it. H15 is interest rates, H6 money, H8 bank loans, G17 industry, G19 consumer
-- credit, H41 the Federal Reserve's balance sheet, Z1 the financial accounts of every sector. Always name the release: it makes the query fast.
SELECT series_code, title, frequency FROM fact.federal_reserve_series WHERE release = 'H15' AND title ILIKE '%10-year%' AND frequency = 'Annual';
SELECT period_end, value FROM fact.federal_reserve WHERE release = 'H15' AND series_code = 'RIFLGFCY10_N.A' ORDER BY 1 DESC LIMIT 12;

-- Economic indicators: which programs there are, then sales tax by state in the newest quarter. Always name the program: it makes the query fast.
-- `is_error` marks a sampling error, `status` holds the letter printed in place of a number; the notes of the program explain it.
SELECT program, title, frequency, published_at::date FROM fact.economic_indicator_program ORDER BY 1;
SELECT area, value FROM fact.economic_indicator WHERE program = 'QTAX' AND category_code = 'QTAXCAT3' AND measure_code = 'T09' AND state_fips IS NOT NULL
AND period_start = (SELECT max(period_start) FROM fact.economic_indicator_value WHERE program = 'QTAX' AND category_code = 'QTAXCAT3' AND measure_code = 'T09') ORDER BY 2 DESC NULLS LAST;

-- Find a national series by its words, then read the table it is printed on (3.2 is the federal budget)
SELECT DISTINCT series_code, label, metric FROM fact.national_account_series WHERE label ILIKE '%customs%';
SELECT l.line_no, s.label, v.amount FROM fact.national_account_line l JOIN fact.national_account_series s USING (series_code)
JOIN fact.national_account v USING (series_code) WHERE l.table_id = 'T30200' AND v.frequency = 'A' AND v.period_start = '2025-01-01' ORDER BY 1;

-- What a BEA table measures, then one line of it for one county
SELECT line_code, description, unit FROM fact.regional_economy_line WHERE table_name = 'CAINC1' ORDER BY 1;
SELECT year, value FROM fact.regional_economy_value WHERE table_name = 'CAINC1' AND line_code = 3 AND geo_fips = '01001' ORDER BY 1;
```

Publishers: [SAIPE](https://www.census.gov/programs-surveys/saipe.html), [SAHIE](https://www.census.gov/programs-surveys/sahie.html),
[Building Permits](https://www.census.gov/construction/bps/), [FHFA](https://www.fhfa.gov/data/hpi), [BEA](https://www.bea.gov/data/economic-accounts/regional) ([national](https://www.bea.gov/data/economic-accounts/national)), [Board of Governors of the Federal Reserve System](https://www.federalreserve.gov/data.htm), [Census economic indicators](https://www.census.gov/econ_datasets/), [BLS QCEW](https://www.bls.gov/cew/).
