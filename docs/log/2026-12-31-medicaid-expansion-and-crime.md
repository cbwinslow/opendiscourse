# Medicaid expansion and crime: no clear difference in violent crime; the property-crime gap was already there

31 December 2026. No Linear issue (Linear not connected in this session). No schema change, nothing loaded.

- [The note](../research/2026-12-31-medicaid-expansion-and-crime.md) compares the 26 places that expanded
  Medicaid in 2014 with the 10 states that never expanded through 2019, using FBI UCR state figures
  (`fact.fbi_crime_monthly`). Method written first, by its own account; both were saved in one commit.
- Violent crime fell 3.9 per 100,000 in expansion states and 1.1 in never-expanded states from 2010-2013
  to 2015-2019: difference -2.8 (middle 95% range -39.4 to +35.1). No clear difference.
- Property crime fell less in expansion states (difference +202, range +42.5 to +366.3), but the same
  divergence existed before 2014 (2009 against 2013: -205, range -358 to -57), so the study does not
  attribute it to the expansion. With seven more states that had not expanded by 2019 the range includes zero
  (+122, -27 to +262).
- Correction recorded in the method: the first run used total state population instead of
  `participated_population` (residents served by reporting agencies). The rates were rerun with the
  right denominator; the conclusion did not change.
- Checked: all 612 state-years of each measure (51 places, 2008-2019) have twelve months; reconstructed yearly rates match the
  publisher's monthly `offense_rate` values within 1 per 100,000; state populations sum to 316.1 million
  (2013) and 328.2 million (2019). Reporting coverage, averaged over states, went from 97.6% to 98.3% in
  expansion states and from 95.6% to 92.0% in never-expanded states.
- Not done: a search of published studies; monthly or event-study analysis; arrests, clearance or
  incarceration outcomes.
