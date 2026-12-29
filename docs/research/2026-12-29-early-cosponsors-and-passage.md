# Do early cosponsors of the other party go with a bill passing?

Date: 2026-12-29. The question and method below were written and committed before any result was computed.

## Why ask

The [first findings](2026-12-29-legislative-audit-and-first-findings.md) show that bills with a cosponsor of the other party became law more often: 5.9% against 1.4% in 2003-2024. Part of that must be timing. A bill that moves stays open longer and collects cosponsors on the way, so the
cosponsor can be the result of success and not a sign of it. This note counts only cosponsors who signed early, before success could attract them.

## Method, fixed in advance

- **Bills:** `hr`, `s`, `hjres`, `sjres` of the 108th to 118th Congress (2003-2024) whose sponsor is a Democrat or Republican. Signing dates are not held before 2003.
- **Cut-off:** day 30 after introduction. A bill is left out if by day 30 it had left committee (reported or discharged), passed a chamber or become law, because its cosponsors may already follow its success. Bills introduced fewer than 30 days before the Congress ended stay in; they had little chance in either group.
- **Groups:** at least one cosponsor of the other party who signed by day 30 and did not withdraw by then, against none.
- **Results:** share that left committee after day 30; share that passed at least one chamber; share that became law.
- **Fair comparison:** the difference within each Congress and chamber, then averaged with the weight of the number of bills, so that a busy year or one chamber cannot make the result. Repeated within topic.
- **Checks:** the same with 14 and 60 days; without commemorations; only bills whose sponsor is in the chamber's majority, and only those in the minority.
- **Expectation:** the gap stays but is smaller than 5.9% against 1.4%.
- **What it cannot show:** cause. Sponsors who seek partners early may also write bills that are easier to pass.

## Answer

**Yes. Bills that had a cosponsor of the other party within 30 days became law 4.4% of the time, the others 0.9%.** The direction is the same in all 22 combinations of Congress and chamber.
The expectation was half right: the gap is smaller in points (3.4 instead of 4.4), but not as a ratio (4.7 times instead of 4.1). So timing does not explain the earlier finding.

128,009 bills were read; 4,025 had already moved by day 30 and are left out, which leaves 45,632 with an early cosponsor of the other party and 78,352 without.

| Within 30 days | Left committee later | Passed a chamber later | Became law |
|---|---|---|---|
| Cosponsor of the other party | 14.7% | 11.3% | 4.4% |
| None | 5.1% | 3.3% | 0.9% |
| Difference within the same Congress and chamber, in points | 9.4 | 8.1 | 3.4 |

| Check | Became law, with | Without | Difference, in points |
|---|---|---|---|
| 14 days | 4.9% | 1.1% | 3.8 |
| 60 days | 3.6% | 0.7% | 2.9 |
| Without commemorations | 4.0% | 0.8% | 3.1 |
| Sponsor in the majority | 4.7% | 1.1% | 3.5 |
| Sponsor in the minority | 3.8% | 0.8% | 3.1 |
| House | 4.7% | 0.9% | 3.8 |
| Senate | 3.7% | 1.0% | 2.7 |
| Also within the same topic | 4.4% | 0.9% | 3.2 |

## Added after the results were seen: is it just more support of any kind?

No. This test was not planned, so read it as a lead and not as a result of the same strength. Bills are grouped by how many cosponsors of either party they had by day 30.

| Early cosponsors | At least one of the other party: became law | Own party only: became law |
|---|---|---|
| 1 | 2.6% of 13,097 | 1.9% of 11,011 |
| 2-4 | 3.2% of 13,244 | 0.7% of 10,786 |
| 5-9 | 4.6% of 8,907 | 0.5% of 7,184 |
| 10 or more | 6.7% of 12,653 | 0.2% of 9,513 |

Bills with no early cosponsor at all became law 1.0% of the time (37,589 bills). More early support goes with more laws only when it crosses the parties. With support from the own party alone, more of it goes with fewer laws. A likely reason, not tested, is that such bills are often
statements of a party's position.

## Limits

- It does not show cause. Sponsors who seek partners early may write bills that are easier to pass.
- **Departure from the method:** withdrawn cosponsors could not be left out, because our records hold no date of withdrawal.
- Bills enacted inside another bill count as not enacted, in both groups.
- Party is the one printed beside the name. An independent who sits with a party counts as neither.
- The 119th Congress is left out because it has not ended.

**Reliability:** the counts are *established*. The adjusted differences are *estimated*. The last table is *exploratory*.

**Reproduce:** `mart.mart_federal_bill_progress` joined to `core.bill_sponsorship` (`metadata->>'sponsorship_date'`, party from `metadata->>'full_name'`).
