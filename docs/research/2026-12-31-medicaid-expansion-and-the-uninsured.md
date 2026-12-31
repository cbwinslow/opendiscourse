# Did the Medicaid expansion of the Affordable Care Act lower the share of poor adults without insurance?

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
