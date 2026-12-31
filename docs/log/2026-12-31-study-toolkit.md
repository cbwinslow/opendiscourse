# Studies share one set of tools for comparing places

2026-12-31, `CLO-354`; no schema change.

- `src/opendiscourse_research/studykit.py`, installed with `uv sync --extra study`: the comparison of places with and without a policy, the same for the years before it, one place left out, groups that start in different years, one table layout and one figure style.
- Run in place of the Medicaid study's own functions, it gives every estimate of that study's `results.csv` and the ranges of its main comparisons to the last digit. The ranges for groups by years since the start differ on purpose:
  the study drew states within each start year, so a year with one state never varied. With its later groups (3, 3, 2, 2, 2, 1, 1 and 1 states) such a 95% range held the truth in 76% of 400 trials with made-up data; drawing all places together, 92%.
- With made-up data and a known effect it finds the effect, and the 95% range of the main comparison holds the truth in at least 170 of 200 trials with 12 places a side. With few places such a range is somewhat too narrow, and with fewer than five the tools refuse to give one.
- A missing value stops a study and is named. Nothing is filled in.
- Not done: the command that gathers a law's votes, lobbying, Code sections and money in one place, and moving the Medicaid script onto these tools.
