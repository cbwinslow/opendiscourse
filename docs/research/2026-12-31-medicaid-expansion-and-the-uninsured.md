# Did the Medicaid expansion of the Affordable Care Act lower the share of poor adults without insurance?

Bills: 111 HR 3590

Date: 2026-12-31. The question and method below were written and committed before the comparison was computed.
One series had been seen before: the yearly figures of Kentucky, read while checking that the table loads. They fall from 40.2% (2013) to 14.3% (2015).

## Why this bill first

The effect of this law has been measured many times by others. If our database gives a similar answer, that is evidence that our insurance, survey and law tables can carry such a study. If it does not, something is wrong with our data or method.

## Method, fixed in advance

- **The law:** Public Law 111-148 (H.R. 3590, 111th Congress) opened Medicaid to adults with incomes up to 138% of the poverty line. Since the Supreme Court's decision of June 2012 each state chooses. That choice makes a comparison possible.
- **Outcome:** percent uninsured among people aged 18 to 64 with incomes at or below 138% of the poverty line, by state and year, 2008-2024. Census, Small Area Health Insurance Estimates: `fact.health_insurance_estimate`, `agecat 1`, `racecat 0`, `sexcat 0`, `iprcat 3`, `county_fips '000'`; for 2013 the `Updated` version.
- **When a state expanded:** the first month in which it reported people in the new adult group to the Centers for Medicare & Medicaid Services (file of 2026-02-05). A state counts as expanded from the first calendar year with at least six such months.
- **Comparison group:** states with nobody in that group up to the end of 2024.
- **Main result:** the change from 2013 to the average of 2015-2019 in the states that expanded in 2014, minus the same change in the comparison states. Every state counts once.
- **Second result:** each group of states that expanded in the same year is compared with the comparison states, from the year before its expansion, and the differences are averaged by years since expansion.
- **Uncertainty:** states drawn at random with replacement, 2,000 times, separately within the two groups; the middle 95% of the results.
- **Test of the assumption:** the two groups should move alike before 2014. The same comparison is made for each year 2008-2012 against 2013.
- **Checks:** weighted by the number of poor adults; without states that covered many of these adults before 2014 (California, Connecticut, Delaware, the District of Columbia, Massachusetts, Minnesota, New Jersey, New York, Vermont, Washington); without Wisconsin, which covers adults up to the poverty line without the expansion;
  the `Original` version of 2013; the average of 2011-2013 as the starting point; each state left out in turn; and incomes of 138-400% of poverty, whom the expansion does not cover.
- **Second source:** the American Community Survey's own table `C27016` (one-year), read from `fact.acs_area_value`. This matters because the main source is a model that also uses Medicaid enrollment.
- **Expectation:** a fall of 5 to 12 points more in the expansion states, and little difference before 2014.
- **What it cannot show:** whether people became healthier, or whether the money was well spent. States chose for themselves, so other differences between them can play a part.

## Answer

**Yes, for the years 2015-2019: the share of poor adults without insurance fell about 5 points more in the states that expanded in 2014 than in the states that never did** (5.2 points; range 2.4 to 7.8). It fell in both groups: from 32.2% to about 16% in the 26 expansion states, and from 41.4% to about 31% in the ten others.
**By 2024 the difference is close to zero, but too uncertain to say it is gone** (0.2 points; range -3.2 to +3.0). The other states came closer; this study does not show why.

![Poor adults without insurance, two groups of states](medicaid-expansion/uninsured_by_group.png)

![Difference by years since expansion](medicaid-expansion/difference_by_year.png)

| Comparison, 2013 to 2015-2019 | Difference, points | Middle 95% |
|---|---|---|
| **Main result** (26 states against 10) | **-5.2** | -7.8 to -2.4 |
| Second source: survey table `C27016` | -5.7 | -8.6 to -2.6 |
| Weighted by the number of poor adults | -6.7 | -9.8 to -3.0 |
| Without ten states with earlier cover | -7.2 | -9.9 to -4.5 |
| Without Wisconsin | -5.4 | -7.9 to -2.6 |
| Original version of 2013 | -5.2 | -7.8 to -2.4 |
| From the average of 2011-2013 | -4.9 | -7.6 to -2.2 |
| Any one state left out | -5.7 to -4.7 | |
| Incomes 138-400% of poverty, not covered by the expansion | -2.8 | -4.3 to -1.1 |

The states that expanded later show the same: 5.6 points one year after the first (14 states), 6.6 after five (8 states). All figures: [results.csv](medicaid-expansion/results.csv).

## What speaks against a simple reading

- **One check did not come out as hoped.** People just above the income limit should not be affected, yet their uninsured share also fell 2.8 points more in the expansion states. Those states may have done more to sign people up, or incomes near the limit may be reported loosely. Part of the 5.2 points may therefore come from something other than the expansion itself.
  **Followed up on 2026-12-31:** that gain is public insurance, so Medicaid reached these people too, and they are not a fair test ([second study](2026-12-31-medicaid-gap-2024.md), which also looks at 2024).
- **The groups did not move quite alike long before the law.** From 2009 to 2012 the difference from 2013 is within 0.6 points, but in 2008 it is 1.7 (range 0.1 to 3.5). For the states that expanded later, none of the five earlier years is clearly different from zero.
- **The two sources are not independent.** Census builds the estimates from the same survey as `C27016`, and adds Medicaid enrollment. The second source shows that the model did not create the result; it is not a second measurement.
- **The figures for 2024 were computed after seeing the first results.** They are a lead, not a finding. The yearly differences shrink from the seventh year on; those years rest on the states that expanded in 2014 to 2016. The survey table gives 1.6 points for 2024 (range -5.0 to +2.1).
- The survey of 2020 was disturbed by the pandemic. It is used only in the yearly figures.
- **Corrected on 2026-12-31:** the ranges by years since expansion first came from drawing states within each start year. A year with one state then never varied, and the ranges of the later groups were too narrow. All states are now drawn together. No estimate changed, and neither did the main result or its range. With the first ranges, one earlier year of the later groups had seemed to differ from zero.
- The ranges leave out the margins of error that Census prints for each state.

## Reliability

| Statement | Tier |
|---|---|
| The uninsured share in each state and year | estimated (Census model) |
| It fell more in expansion states, 2015-2019 | estimated; every version of the comparison and both sources agree |
| All of that extra fall is due to the expansion | not supported: see the check on higher incomes |
| The extra fall is smaller by 2024 | exploratory; whether it is gone cannot be told |

**Does it agree with others?** Decker, Lipton and Sommers found 7.5 points by 2015, 6.8 in adjusted models, for low-income adults in federal survey data ([Health Affairs 2017](https://doi.org/10.1377/hlthaff.2016.1462)). Our -7.2 without the states with earlier cover is close; our main result is smaller. Courtemanche and others
found that the whole law raised coverage by 5.9 points, and by 2.8 in states without the expansion ([2016](https://doi.org/10.1002/pam.21961)); that is about all residents, so the numbers cannot be set side by side. Only the abstracts were read.

## The law in our database

| Question | Answer |
|---|---|
| Who voted for it | Senate, 24 December 2009 (vote 396): 60 yes (58 Democrats, 2 independents), 39 no (all Republicans). House, March 2010 (vote 165): 219 to 212; 34 Democrats and all 178 Republicans voted no |
| Who lobbied on it | 4,986 reports are linked to the bill, 4,922 of them from 2009 and 2010 (`mart_lobbying_bill_links`; reports of later years may mean another bill with that number). Counted before that table's rebuild (CLO-328); count again after it |
| What it wrote | 560 sections of the current U.S. Code are credited to it (`mart_code_section_law`) |
| What the new group cost | $187.8 billion in fiscal 2023, $166.2 billion of it federal; $61.5 billion in fiscal 2015 ([spending.csv](medicaid-expansion/spending.csv)). In every full year the states add up to the file's own national total |

## What the study found out about our data

- **The insurance, survey, vote, lobbying and Code tables carried the study** without a repair. Two sources loaded by different loaders agree within 1.5 points in each group's average up to 2019, and within 2.3 points after.
- **Missing: when each state expanded, and what Medicaid enrolls and costs.** Two small files of the Centers for Medicare & Medicaid Services hold both (since January 2014). They were read directly here and should be loaded.
- **Those files have traps.** One count is written as `74423.0`, `"181,532 "` or `N/A`; a state as `Idaho`, `Idaho ` or `Idaho *`, and the District of Columbia in three ways; dates as `2014-03-31` or `3/31/24`. The notes give other start dates than the enrollment for Nebraska (July 2021, first enrolled October 2020), North Carolina (October, December 2023) and Maine (July 2018, January 2019).
- **A join written by hand against `fact.acs_area_value` can use up the database's locks** ("out of shared memory"): the table has 2,856 parts. `fact.acs_area_numbers` locked 19 objects for the same figure. Use it.

## Repeat it

```bash
uv run --no-project --with "psycopg[binary]" --with numpy --with matplotlib python docs/research/medicaid-expansion/study.py
```

It takes a few seconds, reads the database without changing it, downloads the two files and rewrites the tables and figures beside the script. It stops if a file is no longer the one used here (its SHA-256 is in the script); keeping the files themselves belongs to loading them (CLO-344).

The database is `postgresql:///opendiscourse?port=5434` unless `OPENDISCOURSE_DATABASE_URL` names another (`DATABASE_URL` is not read). It needs the Small Area Health Insurance Estimates of 2008-2024 and table `C27016`, one-year, of 2012-2019 and 2021-2024.
