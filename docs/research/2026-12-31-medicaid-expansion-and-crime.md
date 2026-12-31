# Did the Medicaid expansion make communities safer?

Date: 2026-12-31. The question and method were written and committed before the comparison was
computed: [method](medicaid-expansion-crime/method.md), [script](medicaid-expansion-crime/study.py).
One correction was made after the first run saw that the method named the wrong population column;
it is recorded in the method addendum.

## Answer

**These data cannot show that the 2014 Medicaid expansion changed violent crime.** Violent crime fell
slightly in both groups from 2010-2013 to 2015-2019: by 3.9 per 100,000 in the 25 states and D.C. that
expanded in 2014, and by 1.1 in the 10 states that never expanded. The difference is **-2.8 per 100,000**
(middle 95% range **-39.4 to +35.1**). The range includes zero and is wide. It stays wide when states are
weighted by population (+16.8, range -26.0 to +59.2), when 2014 is included (-3.8), and when D.C. is left
out (+3.6). Leaving out any one place gives a difference from -12.8 to +3.6.

**Property crime is the exception — and it is not evidence of an effect.** Property crime fell less in
the expansion states (-459 per 100,000) than in the never-expanded states (-662): a difference of
**+202** (range **+42.5 to +366.3**). But the two groups were already moving apart before 2014. The
same comparison of 2009 against 2013, the last year before the policy, is **-205** per 100,000 (range -358 to
-57): between 2009 and 2013, relative to the never-expanded states, property crime in the expansion
states rose by 205. The 2010-versus-2013 comparison is -174 (-308 to -35) and 2011-versus-2013 is -145
(-239 to -47). The comparison in 2011-2012 against 2008-2010, when no state had the expansion, was
already **+107** (range -3 to +217). The after-2014 gap therefore continues a divergence that predates
the policy; this study cannot credit Medicaid for it or blame it.

![Violent crime, difference by year](medicaid-expansion-crime/difference_by_year.png)

![Before the expansion and after](medicaid-expansion-crime/before_and_after.png)

| Comparison, 2010-2013 to 2015-2019 | Difference, per 100,000 | Middle 95% |
|---|---|---|
| **Violent crime, main result** (26 places against 10) | **-2.8** | -39.4 to +35.1 |
| Weighted by 2013 population | +16.8 | -26.0 to +59.2 |
| Start average 2011-2013 | +1.4 | -30.6 to +35.2 |
| Start average 2008-2013 | +3.5 | -40.1 to +49.1 |
| Including 2014 in the after-period | -3.8 | -36.0 to +29.8 |
| Without the District of Columbia | +3.6 | -30.2 to +39.4 |
| Falsification, 2011-2012 against 2008-2010 (no expansion yet) | +0.8 | -30.5 to +30.1 |
| Property crime, second outcome | +202.3 | +42.5 to +366.3 |
| Property crime, 2011-2012 against 2008-2010 | +106.7 | -3.1 to +216.6 |

| Before the start: original year against 2013 | Violent crime | Middle 95% | Property crime | Middle 95% |
|---|---|---|---|---|
| 2009 | -13.0 | -52.4 to +24.9 | -204.7 | -358.3 to -56.6 |
| 2010 | +10.1 | -20.7 to +44.8 | -174.0 | -307.8 to -35.2 |
| 2011 | -9.9 | -31.8 to +10.2 | -145.2 | -239.3 to -46.9 |
| 2012 | -10.5 | -25.3 to +2.9 | -36.5 | -112.4 to +33.0 |

All figures: [results.csv](medicaid-expansion-crime/results.csv). The property-crime pre-period rows and
falsification were added after the main results were seen; they are labelled as such in the method.

## Levels and data checks

| Group | Violent crime 2010-2013 | Violent crime 2015-2019 | Property crime 2010-2013 | Property crime 2015-2019 |
|---|---|---|---|---|
| Expanded in 2014 (26 places) | 393.5 | 389.6 | 2,810.8 | 2,351.6 |
| Never expanded (10 states) | 402.1 | 401.0 | 3,223.2 | 2,561.7 |

- All 612 state-years (51 places, 2008-2019) of each measure have twelve months and a positive participated
  population. Each yearly rate matches twelve times the average of the publisher's monthly `offense_rate`
  values, weighted by the residents covered, within 1 per 100,000.
- The 51 state populations sum to 316.1 million in 2013 and 328.2 million in 2019, matching the Census
  resident population to the nearest tenth of a million.
- **Reporting coverage differs by group and over time.** Averaged over states, each
  counting once, the agencies reporting covered 97.6% of
  residents in expansion states in 2010-2013 and 98.3% in 2015-2019, but 95.6% in never-expanded states
  in 2010-2013 and 92.0% in 2015-2019. The lowest state-year coverage was 50.8%. Rates divide by the
  population the reporting agencies serve, which is the best available denominator, but a falling share
  of reporting agencies can move the measured rate for reasons unrelated to crime.

## What speaks against a simple reading

- **The violent-crime range is wide.** It cannot rule out a fall of 39 or a rise of 35 per 100,000. "No
  clear difference" does not mean "no effect".
- **The groups were not identical before 2014.** Point estimates of the pre-2014 violent-crime gap range
  from -13 to +10, all with ranges that include zero, so the visible divergence is not statistically
  clear. But with 36 places there is little power to detect a modest pre-trend.
- **States chose to expand.** Expansion states differ in income, urban share, politics and other
  policies; those differences also move crime.
- **Property crime shows how a pre-existing trend can look like an effect.** Its post-period gap is the
  largest result. The same divergence, in the same direction, is present before 2014: relative to the
  never-expanded states, property crime in expansion states was rising toward 2013 and the post-2014 gap
  continues that movement.
- **UCR data are voluntary reports.** Changes in what agencies report, or in reporting rates, can move
  the counts and the share of residents covered without any change in crime.

## Reliability

| Statement | Tier |
|---|---|
| State-year violent and property crime rates from our FBI table | established |
| No clear difference in violent-crime change between the two groups, 2015-2019 | estimated; range includes zero under every version |
| The property-crime difference is due to Medicaid expansion | not supported (pre-2014 divergence is similar or larger) |
| Medicaid expansion had no effect on crime | not shown; the range is too wide |

**What it cannot show:** whether Medicaid expansion caused a change in crime; whether any effect is large
enough to matter to a person's risk; anything about individuals.

## Other work on this question

The published literature is mixed. Some studies find reductions in crime after Medicaid expansion and
others find none. A search of the published work was not done for this note; this is a check of what our
own data can carry, not a systematic review.
