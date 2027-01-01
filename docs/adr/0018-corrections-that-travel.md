# 0018: Corrections to published data travel with the project

Status: accepted, 2027-01-01 (Linear CLO-368). The operator chose to build it and to join the 52 confirmed people.

## Question
We find errors in published data: one politician under two numbers, a term in the wrong chamber, a trade dated after its report. How do we
record the correction, and how does everyone who uses the project get it, without doing anything?

People get the data in two ways. Some clone the project and load everything from the publishers, so a fix made by hand in our database never
reaches them. Others receive a copy of the database, so they need to see what was changed.

## Options
1. **Fix rows in our database.** Quick, but lost at the next load and invisible to others.
2. **Tell users what to fix.** Honest, but every user repeats the work and most will not.
3. **Keep corrections as files in the project, applied by the load itself.** More work once; every copy then gets the same result.

## Decision
Option 3, with three kinds of correction that are treated differently.

| Kind | Where | What happens to the data |
|---|---|---|
| The publisher itself has joined two records | `inventory/corrections/openstates_joined_people.csv`, written by `scripts/find_merged_people.py` | Joined by the publisher's numbers, only where the status is `confirmed` |
| We decided that two records are one person | `inventory/identity_exceptions.yaml` (ADR 0005), one reviewed entry with sources | Joined by `research-db apply-corrections` |
| The publisher printed something wrong | `inventory/corrections/known_errors.yaml` | The stored row stays as printed; the better value and its source stand in the file |

- **Never by name.** A pair enters the list only when one file of the publisher holds both numbers. The publisher looks for its doubles by name
  within a state, so each pair must also pass our tests (no shared roll call, no other birthday, no two seats at once) and have a source other
  than the publisher that somebody has read. `likely` (a source matched only by name and state) and `review` are not joined.
- **A source rebuild** applies the joins as a last step of `research-db build`, and the monthly OpenStates refresh applies them before
  it loads the states: a person whose two numbers still belong to two records would be skipped, with their votes.
- **A copied database** already has the joins. Both old numbers stay in `core.person_identifier` and point to the one person, so a user's own
  list with the old numbers still works. `ingest.person_merge` says what was joined and when.

## What was built
1. `research-db apply-corrections [--dry-run]` joins the confirmed rows and the entries of `identity_exceptions.yaml`, and stores both files as
   `core.person_double` and `core.known_error`, so a researcher without the files sees them. It is a step of `research-db build` and of the
   monthly OpenStates refresh, and a second run changes nothing. Loaders read the same list, so a rebuild never creates the second person.
2. A joined person keeps everything: the kept record takes a birthday or gender it lacks, and `ingest.person_merge.duplicate_record` holds the
   whole joined record (its row, its numbers, and name assertions that gave way).
3. The check `confirmed-doubles-joined`.

Not built: a charter for `github.com/openstates/people` (public domain, CC0) and keeping its files as evidence like any other source.

## Consequences
- A new correction is one line in a file, reviewed in a pull request, and reaches everyone with the next version.
- First made from commit `62845fdc` of openstates/people and our OpenStates files of July, October and December 2026.
- The list must be made again at each refresh, because the publisher is still joining records: `scripts/find_merged_people.py --check`.
- Undoing a join stays manual work, from `duplicate_record` and the numbers in the OpenStates tables. That is why a doubtful pair waits.
