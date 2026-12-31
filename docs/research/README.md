# Studies and research notes

Studies made with the data in this database. Each asks one question. This page gives the question, the data and the
files, not the results: read a study for its answer and for what it cannot show.

## Studies

| Study | Question | Data and period | Files |
|---|---|---|---|
| [Early cosponsors and passage](2026-12-29-early-cosponsors-and-passage.md) | Do early cosponsors of the other party go with a bill passing? | Bills of the 108th to 118th Congress, 2003-2024 | In the note |
| [Medicaid expansion and the uninsured](2026-12-31-medicaid-expansion-and-the-uninsured.md) | Did the Medicaid expansion of the Affordable Care Act lower the share of poor adults without insurance? | Census insurance estimates by state, 2008-2024 | [Folder](medicaid-expansion/) |
| [The Medicaid gap by 2024](2026-12-31-medicaid-gap-2024.md) | Why did the gap close by 2024, and why did people above the income limit gain too? | Follows the study above | [Folder](medicaid-gap-2024/) |
| [Medicaid expansion and crime](2026-12-31-medicaid-expansion-and-crime.md) | Did violent crime fall more in the states that expanded Medicaid in 2014 than in the states that never expanded? | FBI crime figures by state, 2008-2019 | [Folder](medicaid-expansion-crime/) |
| [Early end of CARES Act unemployment benefits](2026-12-31-cares-benefits-early-end.md) | Did jobs grow faster in the states that ended the benefits early? | Jobs by state, April to August 2021 | [Folder](cares-benefits-early-end/) |
| [The $10,000 cap on state and local taxes](2026-12-31-state-tax-deduction-cap.md) | Who lost the deduction, whose taxes rose, and how did members vote? | Income tax by congressional district, tax years 2017 and 2018; House votes of the 115th Congress | [Folder](state-tax-deduction-cap/) |

## Summaries of the 119th Congress (2025-2026)

| Summary | What it covers | Files |
|---|---|---|
| [Member report cards](2026-12-31-what-the-119th-congress-report-card-shows.md) | Votes, bills and campaign money of House and Senate members | [Folder](member-report-cards-119th/) |
| [House stock trades](2026-12-31-house-stock-trades-119th.md) | Trades that House members reported, as filed | In the note |

## Other notes

The other files in this folder are audits of the data, source checks and design notes, named by date. Two help in reading
the studies: [what the legislative data holds and lacks](2026-12-29-legislative-audit-and-first-findings.md) and
[how the report card measures are defined](2026-12-29-member-report-card-measures.md).

**Adding a study:** put its files in a folder here and add a row above. Give the question, not the result.

## How a study is written

The study itself is `docs/research/YYYY-MM-DD-<subject>.md`, directly in this folder; the explorer does not look in subfolders. Its data, script and figures go in a folder beside it.

The first one in this shape is about the Medicaid expansion (2026-12-31). Write and commit the first three parts before computing the result.

1. **Title:** the question, in plain words.
2. **Top lines:** `Date: YYYY-MM-DD`, and `Bills: 111 HR 3590, 117 HR 5376` if it is about certain federal bills. The explorer then links the study from those bills' pages. The line must be among the first 12.
3. **Method, fixed in advance:** the data (tables and filters), the groups compared, the main result, the checks, what you expect, and what the study cannot show.
4. **Answer:** the result first, in one or two sentences with its range, then tables and figures. Say where the expectation was wrong.
5. **What speaks against a simple reading:** other explanations, and checks that disagree.
6. **Reliability:** established, estimated or exploratory, and why.
7. **Gaps found in our data**, with their Linear issues.
8. **Repeat it:** the command or script, kept beside the note in a folder of its own.

No verdicts about people, and no claim of cause that the method cannot carry.
