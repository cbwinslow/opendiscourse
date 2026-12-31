# Method, written before any result was computed (31 December 2026)

This follows [the first Medicaid study](../2026-12-31-medicaid-expansion-and-the-uninsured.md) (H.R. 3590, 111th Congress). Two leads were seen there: by 2024 the difference between the two groups of states was near zero, and people at
138-400% of the poverty line, whom the expansion does not cover, also gained more insurance in the expansion states. Those two facts are known here. The figures by narrower income band and by kind of insurance have not been looked at.

**Data.** American Community Survey, one-year tables by state: `C27016` (any insurance), `C27017` (private), `C27018` (public), each by income band. Adults of 19 to 64 (18 to 64 in the older tables). 2020 has no such table.
Shares are percent of the people in the band. A person can have private and public insurance at once, so the two do not add up exactly.

**Groups,** as in the first study: 26 states (with D.C.) that expanded in 2014, and the ten that had not by the end of 2024. States that expanded in between are left out. All differences are expansion states minus the others, each state counted once,
with the 95% range of `studykit.compare`.

## Question 1: why had the difference gone by 2024?

Three explanations, each with its own footprint from 2019 to 2024:

| Explanation | What it predicts |
|---|---|
| **A. Cheaper marketplace plans** (larger federal subsidies from 2021, P.L. 117-2 and P.L. 117-169) | In the ten states subsidies start at 100% of the poverty line, and people of 100-137% have no Medicaid. Private insurance should rise there more than in the expansion states at **100-137%**, and not below 100% |
| **B. Medicaid was cut back** when the pandemic rule against removals ended (April 2023) | Public insurance should fall in the expansion states from 2022 to 2024, more than in the others, also below 100% |
| **C. Other people** in the band | The share of adults who are below 138% should change differently in the two groups |

- **Main test:** private insurance at 100-137%, 2019 to 2024. A is supported only if the range leaves out zero on the predicted side **and** the same figure below 100% is smaller. If both bands move alike, A is not enough.
- B is supported only if the range for public insurance below 138%, 2022 to 2024, leaves out zero on the negative side.
- C is supported only if the range for the share of adults below 138%, 2019 to 2024, leaves out zero. It would show that the mix changed, not how much of the gap that explains.
- More than one can be true. Several tests are made, so a single range that barely leaves out zero is called weak.

## Question 2: why did people at 138-400% gain more, 2013 to the average of 2015-2019?

- **Medicaid reaching past its limit** (incomes that change in the year, or are reported loosely) predicts more public insurance in the expansion states, and more at 138-199% than at 200-399%.
- **Something else about these states** (sign-up help, state marketplaces, a stronger economy) predicts more private insurance.
- **Main test:** public insurance at 138-199%.

**Checks:** without Wisconsin, which covers adults up to the poverty line; without the ten states with earlier cover (question 2); 2017 and 2018 against 2019 as years before; each state left out once for the main tests.

**What it cannot show:** the cause for any one person; whether cover was good or affordable; or the effect of the subsidies on their own, because prices, incomes and state campaigns changed too. The survey's own margins of error are not in the ranges.
