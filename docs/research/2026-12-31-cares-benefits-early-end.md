# Ending the CARES Act's unemployment benefits early: did jobs grow faster in those states?

Bills: 116 HR 748

**Law:** P.L. 116-136 (CARES Act, H.R. 748, 116th Congress), signed 27 March 2020. It created three federal unemployment programs: a weekly supplement, extra weeks, and benefits for people outside the regular system.
Later laws extended them to 4 September 2021. States could leave earlier, and 18 ended all three in June 2021.

## Answer

1. **Jobs did not grow faster in the states that ended the benefits early.** From April to July and August 2021 jobs grew by 1.2% in the average early state and by 1.7% in the average state that kept them. The difference is -0.45 points (95% range -0.84 to -0.08).
2. **That does not show that ending them cost jobs.** The two groups were already moving apart before anything ended: from December to April the states that kept the benefits were gaining on the others.
   They had lost more jobs (6.1% below February 2020 in April 2021, against 2.7%), so they had more to regain. Comparing states with an equal gap, the difference is -0.06 points (-0.44 to 0.32): none can be seen.
3. **By the rule fixed beforehand the result is not clear**, because the groups did not move alike before. These data cannot rule out a small gain or a small loss of jobs, up to about 0.4%.

![Difference in jobs by month](cares-benefits-early-end/difference_by_month.png)

![The same comparison in other years](cares-benefits-early-end/other_years.png)

| Comparison, early states minus the others | Difference | 95% range |
|---|---|---|
| **Jobs, April to July and August 2021** | **-0.45%** | **-0.84 to -0.08** |
| The same, at an equal gap to February 2020 | -0.06% | -0.44 to 0.32 |
| The same, states weighted by their jobs | -0.13% | -0.74 to 0.34 |
| Jobs, to October to December 2021, when the programs had ended everywhere | -0.88% | -1.48 to -0.29 |
| Leisure and hospitality jobs | -4.51% | -6.25 to -2.96 |
| Unemployment rate | 0.18 points | -0.03 to 0.42 |
| Share of people employed | -0.32 points | -0.51 to -0.13 |

- **Before the end:** jobs in December 2020 to March 2021, against April, differ clearly in all four months (0.92, 0.77, 0.35 and 0.29). October and November do not.
- **Other years:** between April and summer the groups differed by -0.03 to 0.25 points in 2018, 2019, 2022, 2023 and 2024. 2021 stands out, as does the recovery from the pandemic.
- **One place left out,** whichever it is: -0.51 to -0.36.
- **The gap kept growing after September,** when no state paid these benefits any more. That fits a recovery that ran at different speeds better than an effect of the benefits.

All figures: [results.csv](cares-benefits-early-end/results.csv).

## Reliability

| Statement | Tier |
|---|---|
| Jobs grew more slowly in the 18 states from April to summer 2021 | established (employers' reports, corrected yearly by the publisher) |
| No difference can be seen at an equal gap to February 2020 | estimated: it assumes that the recovery follows the gap in a straight line |
| What ending the benefits did to jobs | not answered here |

**Does it agree with others?** Published studies follow people, which state totals cannot do, and find gains of different size. Only their abstracts and summaries were read, and for the second its working paper in part.

- [Coombs and others, 2022](https://doi.org/10.1257/pandp.20221009): among people on benefits in April 2021, the share receiving them fell by 36.3 points and the share employed rose by 6.8. Average benefits fell by $2,529 and earnings rose by $292.
- [Holzer, Hubbard and Strain, 2021](https://www.nber.org/papers/w29575): had all states ended them in June, the employed share of the nation would have been 0.1 to 0.2 points higher in July and August. An effect that small would not be visible here.
- [Arbogast and Dupor, 2022](https://www.stlouisfed.org/publications/review/2022/06/23/increasing-employment-by-halting-pandemic-unemployment-benefits): 29 more people employed for every 100 recipients, or 3.4 million by September had all states stopped in June.
  That is about 2.3% of all jobs, far more than anything seen here. They measure by recipient, with other controls and to September, so the two are not directly comparable.

**Mind.** All but one of the 26 governors who announced an early end were Republicans, so other policies differed too. The unemployment rate and the employed share come from a model that uses regular benefit claims and job counts
([method](https://www.bls.gov/lau/laumthd.htm)), so they are not independent evidence. Nothing here says whether ending the benefits was right, or how the people who lost them fared.

## What the study found out about our data

- The job figures needed are complete: 51 places, 96 months, two series each. In April and August 2021 the 51 places add up to the national count within 0.1%, in September within 0.3%.
- Looking up a Bureau of Labor Statistics series by its ID alone scans every survey and timed out after 50 seconds. With the survey's number range (60,000,000,000 to 61,000,000,000 for state jobs) the whole study takes seconds.
- The dates on which states left the programs are published in a report, not as data. They are written into the script.

## Method, fixed before the result

[The method](cares-benefits-early-end/method.md) was committed before any figure was computed, and its addendum too. Nothing was added afterwards. The groups and dates come from Table 1 of Congressional Research Service report
[R46687](https://www.congress.gov/crs-product/R46687), which reports what the Department of Labor told it.

## Repeat it

```bash
uv run --extra study python docs/research/cares-benefits-early-end/study.py
```

It works from [data.csv](cares-benefits-early-end/data.csv). Delete that file to read the database again (read-only); later corrections by the publisher can then change the figures a little.
