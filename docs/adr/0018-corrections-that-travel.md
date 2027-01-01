# 0018: Corrections to published data travel with the project

Status: proposed, 2027-01-01 (Linear CLO-368). Waits for the operator, because a join of two people is hard to undo.

## Question
We find errors in published data: one politician under two numbers, a term in the wrong chamber, a trade dated after its report. How do we
record the correction, and how does everyone who uses the project get it, without doing anything?

People get the data in two ways. Some clone the project and load everything from the publishers, so a fix made by hand in our database never
reaches them. Others receive a copy of the database, so they need to see what was changed.

## Options
1. **Fix rows in our database.** Quick, but lost at the next load and invisible to others.
2. **Tell users what to fix.** Honest, but every user repeats the work and most will not.
3. **Keep corrections as files in the project, applied by the load itself.** More work once; every copy then gets the same result.

## Decision (proposed)
Option 3, with three kinds of correction that are treated differently.

| Kind | Where | What happens to the data |
|---|---|---|
| The publisher itself has joined two records | `inventory/corrections/openstates_joined_people.csv`, written by `scripts/find_merged_people.py` | Joined by the publisher's numbers, only where the status is `confirmed` |
| We decided that two records are one person | `inventory/identity_exceptions.yaml` (ADR 0005), one reviewed entry with sources | Joined by `research-db merge-people` |
| The publisher printed something wrong | `inventory/corrections/known_errors.yaml` | The stored row stays as printed; the better value and its source stand in the file |

- **Never by name.** A pair enters the list only when one file of the publisher holds both numbers. The publisher looks for its doubles by name
  within a state, so each pair must also pass our tests (no shared roll call, no other birthday, no two seats at once) and have a source other
  than the publisher that somebody has read. `likely` (a source matched only by name and state) and `review` are not joined.
- **A source rebuild** applies the joins as a last step of `research-db build`, after the state records, and again after each refresh.
- **A copied database** already has the joins. Both old numbers stay in `core.person_identifier` and point to the one person, so a user's own
  list with the old numbers still works. `ingest.person_merge` says what was joined and when.

## What has to be built before the first join
1. `merge-people` reads the confirmed rows of the list as well.
2. A joined person keeps everything: today the second `core.person` row is deleted, and its birthday, gender and `metadata` are not copied or kept.
   Fill what the kept record lacks, and keep the whole deleted row in `ingest.person_merge`.
3. The build step, and a check that no confirmed pair still has two people.
4. A table of `known_errors.yaml` in the database, so that a researcher without the files sees them.
5. A rehearsal on the test database; then the live run while nothing else loads, and the `mart` tables rebuilt.
6. A charter for `github.com/openstates/people` (public domain, CC0): kept as evidence like any other file.

## Consequences
- A new correction is one line in a file, reviewed in a pull request, and reaches everyone with the next version.
- First made from commit `62845fdc` of openstates/people and our OpenStates files of July, October and December 2026.
- The list must be made again at each refresh, because the publisher is still joining records: `scripts/find_merged_people.py --check`.
- Undoing a join stays manual work. That is why a doubtful pair waits.
