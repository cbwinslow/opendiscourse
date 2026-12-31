# Did the Medicaid expansion make communities safer?

Date: 2026-12-31. The method was written before the comparison was
computed (method and results were saved to the project together, so its history cannot confirm the order): [method](medicaid-expansion-crime/method.md), [script](medicaid-expansion-crime/study.py).
One correction was made after the first run saw that the method named the wrong population column;
it is recorded in the method addendum.

## Answer

**These data cannot show that the 2014 Medicaid expansion changed violent crime.** Violent crime fell
slightly in both groups from 2010-2013 to 2015-2019: by 3.9 per 100,000 in the 25 states and D.C. that
expanded in 2014, and by 1.1 in 10 states that had still not expanded at the end of 2024. The difference is **-2.8 per 100,000**
(middle 95% range **-39.4 to +35.1**). The range includes zero and is wide. It stays wide when states are
weighted by population (+16.8, range -26.0 to +59.2), when 2014 is included (-3.8), and when D.C. is left
out (+3.6). Leaving out any one place gives a difference from -12.8 to +3.6. Seven more
states (ID, MO, NE, NC, OK, SD, UT) had not expanded by 2019 either; with them among the others it is
-17.8 (-48.5 to +13.9).

**Property crime differs in the main comparison, but this is not evidence of an effect.** Property crime fell less in
the expansion states (-459 per 100,000) than in the never-expanded states (-662): a difference of
**+202** (range **+42.5 to +366.3**). With the seven other states added, the difference is
+122 and its range includes zero (-26.7 to +262.3), so it depends on which states are compared. The two
groups were also already moving apart before 2014. The same comparison of 2009 against 2013, the last
year before the policy, is **-205** per 100,000 (range -358 to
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
| Property crime, 2011-2012 against 2008-2010 * | +106.7 | -3.1 to +216.6 |
| Violent crime, with the 7 states that expanded from 2020 on (26 against 17) * | -17.8 | -48.5 to +13.9 |
| Property crime, with the 7 states that expanded from 2020 on (26 against 17) * | +121.6 | -26.7 to +262.3 |
| Violent crime, without 10 places that covered many adults before 2014 (16 against 10) * | +22.3 | -11.6 to +57.7 |
| Property crime, without 10 places that covered many adults before 2014 (16 against 10) * | +245.0 | +58.3 to +432.9 |

\* Added after the main results were seen.

| Before the start: original year against 2013 | Violent crime | Middle 95% | Property crime | Middle 95% |
|---|---|---|---|---|
| 2009 | -13.0 | -52.4 to +24.9 | -204.7 | -358.3 to -56.6 |
| 2010 | +10.1 | -20.7 to +44.8 | -174.0 | -307.8 to -35.2 |
| 2011 | -9.9 | -31.8 to +10.2 | -145.2 | -239.3 to -46.9 |
| 2012 | -10.5 | -25.3 to +2.9 | -36.5 | -112.4 to +33.0 |

All figures: [results.csv](medicaid-expansion-crime/results.csv). The property-crime figures in the
second table were also added after the main results were seen; the file and the method label every such row.

## Levels and data checks

| Group | Violent crime 2010-2013 | Violent crime 2015-2019 | Property crime 2010-2013 | Property crime 2015-2019 |
|---|---|---|---|---|
| Expanded in 2014 (26 places) | 393.5 | 389.6 | 2,810.8 | 2,351.6 |
| Never expanded (10 states) | 402.1 | 401.0 | 3,223.2 | 2,561.7 |

- All 612 state-years (50 states and D.C., 12 years) of each measure have twelve months and a positive
  participated population. Each yearly rate matches twelve times the average of the publisher's monthly
  `offense_rate` values, weighted by the residents covered, within 1 per 100,000.
- The 51 state populations sum to 316.1 million in 2013 and 328.2 million in 2019, matching the Census
  resident population to the nearest tenth of a million.
- **Reporting coverage differs by group and over time.** Averaged over states, each
  counting once, the agencies reporting covered 97.6% of residents in expansion states in 2010-2013 and
  98.3% in 2015-2019, but 95.6% and 92.0% in never-expanded states. Counting residents instead, the
  shares are 98.2% and 98.4%, against 98.1% and 96.6%. The lowest state-year coverage was 50.8%
  (Hawaii, 2014); Mississippi's fell from 77.5% in 2010 to 52.5% in 2018. Rates divide by the
  population the reporting agencies serve, which is the best available denominator, but a falling share
  of reporting agencies can move the measured rate for reasons unrelated to crime.

## What speaks against a simple reading

- **The violent-crime range is wide.** It cannot rule out a fall of 39 or a rise of 35 per 100,000. "No
  clear difference" does not mean "no effect".
- **The groups were not identical before 2014.** Point estimates of the pre-2014 violent-crime gap range
  from -13 to +10, all with ranges that include zero, so the visible divergence is not statistically
  clear. But with 36 places there is little power to detect a modest pre-trend.
- **Some places had covered many of these adults before 2014**: CA, CT, DE, DC, MA, MN, NJ, NY, VT and WA.
  For them 2014 changed less. Without them the reading is the same (table above).
- **States chose to expand.** Expansion states differ in income, urban share, politics and other
  policies; those differences also move crime.
- **Property crime shows how a pre-existing trend can look like an effect.** Its post-period gap is the
  largest result. The same divergence, in the same direction, is present before 2014: relative to the
  never-expanded states, property crime in expansion states was rising toward 2013 and the post-2014 gap
  continues that movement.
- **The FBI changed its definition of rape in 2013.** We have not checked how this series handles the change.
- **UCR data are voluntary reports.** Changes in what agencies report, or in reporting rates, can move
  the counts and the share of residents covered without any change in crime.

## Reliability

| Statement | Tier |
|---|---|
| State-year violent and property crime rates from our FBI table | established |
| No clear difference in violent-crime change between the two groups, 2015-2019 | estimated; range includes zero under every version |
| The property-crime difference is due to Medicaid expansion | not supported (a divergence of similar size before 2014; the range includes zero with 17 comparison states) |
| Medicaid expansion had no effect on crime | not shown; the range is too wide |

**What it cannot show:** whether Medicaid expansion caused a change in crime; whether any effect is large
enough to matter to a person's risk; anything about individuals.

## Other work on this question

Published studies were not searched for this note, so it says nothing about what they find. It is a check
of what our own data can carry.
