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
