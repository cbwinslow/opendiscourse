# Method, written before any result was computed (31 December 2026)

**Law.** The Affordable Care Act (P.L. 111-148, H.R. 3590, 111th Congress) opened Medicaid to adults with
incomes up to 138% of the poverty line. After the Supreme Court's decision of June 2012, each state chose
whether to expand. Twenty-six states and the District of Columbia had people in the new adult group from
2014; ten states still had none at the end of 2024.

**Question.** Did violent crime fall more in the states that expanded Medicaid in 2014 than in the states
that never expanded?

**Groups**, from the same expansion dates used in
[the uninsured study](../2026-12-31-medicaid-expansion-and-the-uninsured.md) (CMS new-adult-group
enrollment, file of 2026-02-05):

- *Expanded in 2014, 26 places:* AZ, AR, CA, CO, CT, DE, DC, HI, IL, IA, KY, MD, MA, MI, MN, NV, NJ, NM,
  NY, ND, OH, OR, RI, VT, WA, WV.
- *Never expanded through 2019, 10 states:* AL, FL, GA, KS, MS, SC, TN, TX, WI, WY.
- *Left out, 8 states that expanded in 2015-2019* (AK, IN, LA, ME, MT, NH, PA, VA), because the coverage
  of their residents changed in the middle of the period; and states that expanded from 2020 on.

**Main measure.** Violent crime rate per 100,000 residents, by state and year, 2008-2019. The Federal
Bureau of Investigation's Uniform Crime Reporting counts held in `fact.fbi_crime_monthly`
(`offense = 'violent-crime'`). Each year's count is the sum of the twelve monthly `offense_count` values;
the population at risk is the mean of the twelve monthly `participated_population` values (the residents
served by the agencies that reported that month); the rate is 100,000 × count / participated_population.
The yearly rate is checked against the publisher's twelve monthly `offense_rate` values. A state-year
without twelve months stops the study: nothing is filled in.

**Main comparison.** The change from the average of 2010-2013 to the average of 2015-2019, in the 26
places that expanded in 2014 minus the same change in the 10 states that never did. Every place counts
once. The range is the middle 95% of 2,000 draws of states with replacement, separately within each
group (`studykit.compare`).

**The answer counts as clear only if** the range leaves out zero, and the two groups moved alike before
2014. The pre-period check is the same comparison for each year 2009-2012 against 2013.

**Checks fixed now:**

1. Each place weighted by its 2013 population.
2. Each state left out in turn.
3. The starting average taken from 2011-2013, and from 2008-2013.
4. 2014 included in the after-period (2014-2019 against 2010-2013).
5. The same comparison for property crime per 100,000 as a second outcome.
6. The 25 states without the District of Columbia against the same 10 states.
7. The same main comparison for 2008-2012 (a period when no state had the expansion) as a falsification
   test: a difference there is a warning about the method, not an effect.
8. Data integrity: every one of the 51 state-years 2008-2019 has twelve months and a positive
   participated population; the yearly rate is recomputed from the monthly `offense_rate` values and must
   agree within 1 per 100,000; the monthly state population sums are printed for a reader to compare with
   published national totals. The table has no separate national row to add them up against. Reporting
   coverage is reported by group and period.

**What it cannot show.** Whether Medicaid expansion caused a change in crime, or whether any effect is
large enough to matter to a person's risk. States chose whether to expand, so their other policies,
economies and trends differ too. UCR counts are voluntary agency reports gathered by the states; the
coverage figure is the share of residents the reporting agencies serve, and it changes over time. Crime
has many causes. Nothing here speaks about individuals.

## Addendum: corrected denominator (made after seeing the first results)

The method above was written and committed before any comparison was computed, but it named the wrong
column for the population: it said the mean of the monthly `population` values, which is the total
resident population of the state. The table's `coverage_pct` and a first look at Mississippi showed that
reporting agencies covered only 54-69% of residents there, and the publisher's own `offense_rate` divides
by `participated_population`, the residents served by those agencies. The first computation therefore
understated crime rates wherever reporting coverage was below 100%. It was rerun with
`participated_population` as the denominator, and every figure in the note and in the files is from the
corrected run. The correction was made before the note was written; the conclusion (no clear difference
for violent crime; the property-crime difference was already present before 2014) is the same in both
runs. Reporting coverage is lower and fell over the period in the never-expanded states (95.6% to 92.0%)
while staying flat in the expansion states (97.6% to 98.3%); this is a reason to treat measured changes
with caution.

## Addendum: added after the main results were seen

The property-crime difference was large and its range left out zero, so the same pre-period and
falsification checks were run for property crime, which had not been fixed above. They are labelled as
added after the results in the note and in `results.csv`.

## Addendum: corrections and checks added in review (31 December 2026)

The text above is left as written. Nothing in the planned comparisons changed. Corrected here:

- The expanded group is 25 states and the District of Columbia, 26 places in all.
- "Never expanded through 2019" is too narrow a name for the 10 comparison states: they had still not expanded
  at the end of 2024. Seven more (ID, MO, NE, NC, OK, SD, UT) had not expanded by 2019 either. Both outcomes
  were computed again with these seven among the comparison states. For property crime the range then includes
  zero.
- Both outcomes were computed again without the ten places that had covered many of these adults before 2014,
  the list used in [the uninsured study](../2026-12-31-medicaid-expansion-and-the-uninsured.md).
- "Every one of the 51 state-years" means 51 places in each of 12 years: 612 state-years for each measure. The
  script now stops if any is absent.
- The yearly rate is checked against twelve times the average monthly rate, weighted by residents covered.
- Mississippi's coverage was 52.5% to 77.5% in 2008-2019, not 54-69%.
- The coverage figures in the first addendum are averages over states, each counting once.
- New Hampshire first reported people in the new group in August 2014. It is left out with the states of
  2015-2019 because the uninsured study counts a state from its first year with at least six such months.
- The script prints the yearly population of the 51 places, the mean of the twelve months, not monthly sums.
- This file and the results were saved to the project in one commit, so its history cannot show which came first.
