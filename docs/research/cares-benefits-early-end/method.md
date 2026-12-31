# Method, written before any result was computed (31 December 2026)

**Law.** The CARES Act (P.L. 116-136, H.R. 748, 116th Congress) created three federal unemployment programs: a weekly supplement (FPUC), extra weeks (PEUC) and benefits for people
outside the regular system (PUA). Later laws extended them to 4 September 2021. A state could leave with 30 days' notice.

**Question.** Did jobs grow faster in the states that ended all three programs in June 2021 than in those that kept them until September?

**Groups**, from Table 1 of Congressional Research Service report R46687 (31 January 2022), which reports what the Department of Labor told it:

- *Ended early, 18 states:* AL, AR, GA, ID, IA, MS, MO, MT, NE, NH, ND, OK, SC, SD, TX, UT, WV, WY. All three programs ended between 12 and 26 June 2021.
- *Kept, 24 states and D.C.:* every place that gave no notice.
- *Left out, 8 states:* AK, AZ, FL and OH ended only the supplement; TN and LA ended in July; courts stopped IN and MD.

**Main measure.** Nonfarm payroll jobs, seasonally adjusted (Bureau of Labor Statistics, State and Area Employment, held in `fact.bls_value`, survey `sm`). Employers report them, so losing a benefit cannot change the count by itself.
The number is the change in 100 x log(jobs), about a percent, from April 2021 to the average of July and August 2021. April is the last month before the first announcement (Montana, May).
June is left out because the programs ended during it. September is left out because the count is taken in the week of the 12th, after the programs had ended everywhere.

**Main comparison.** Average change of the 18 minus average change of the 25, each place counted once, with the 95% range from `studykit.compare`.

**The answer counts as clear only if** the range leaves out zero, and the two groups moved alike before.

**Checks fixed now:**

1. Before: October 2020 to March 2021, each month against April 2021.
2. The same April to July and August comparison, with the same groups, in 2018, 2019, 2022, 2023 and 2024, when nothing ended.
3. How far each state still was below February 2020: a straight-line adjustment for the gap in April 2021, because states that lost more jobs had more to regain.
4. Places weighted by their jobs in April 2021; and every place left out once.
5. After the programs had ended everywhere: October to December 2021.

**Second measures:** jobs in leisure and hospitality; the unemployment rate and the share of people employed (`fact.local_unemployment`). The last two come from a model, so they weigh less here.

**What it cannot show:** whether ending the programs was right, what happened to the people who lost them, or any effect smaller than the range. All but one of the 26 governors who announced an early end were Republicans, so other policies differed too.

## Addendum, 31 December 2026, still before any result

- "Every place that gave no notice" means the 24 states and D.C. only. Puerto Rico and the Virgin Islands are not in either group.
- If the range includes zero, the finding is "these data cannot show an effect smaller than the range", not "no effect". The five other years show how far the two groups drift apart when nothing ends.
- Check 3 is not in `studykit`: the change is regressed on an early-end marker and the April 2021 gap to February 2020, and its range comes from drawing states again within each group.
- Anything added after seeing results is labelled so in the report; this file then stays as it is.
