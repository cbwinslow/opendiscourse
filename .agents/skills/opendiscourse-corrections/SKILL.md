---
name: opendiscourse-corrections
description: 'Record and handle an error found in published OpenDiscourse data, or two records of one person. Use when a date, office, chamber, amount or identity looks wrong, when a study finds an impossible value, when politicians appear twice, after an OpenStates refresh, or when the user mentions corrections, duplicates, merges or errata.'
---

# OpenDiscourse corrections

A correction is a line in a file that ships with the project, never an edit of a row. Read
`docs/adr/0018-corrections-that-travel.md` first: it says which kinds exist and what may be applied today.

## 1. Find out whose error it is

Open the retained file (`ingest.current_artifact`) and compare it with our row.

| The retained file says | Then |
|---|---|
| something other than our row | Our reader is wrong. Fix the loader with a test and reload. This is not a correction. |
| the same as our row, and a better source disagrees | Publisher's error: step 2 |
| the same, and no source settles it | Publisher's error with `correct: unknown`. Never guess. |
| two records, one person | Step 3 |

## 2. Publisher's error

Add an entry to `inventory/corrections/known_errors.yaml` with an official page as evidence where there is one. The stored row stays.
If a data check found it, copy the check's exact lines into the entry's `problems` after confirming each one at the source: the check then counts them
but fails only on a new or changed line. Never list a line that nobody confirmed.
In a study, leave such records out or show both values, and say how many.

## 3. Two records of one person

Never decide by name, even when it is rare.

1. Get the publisher's newest people files in an empty folder outside the checkout:
   `git clone --depth 1 https://github.com/openstates/people.git <folder>`
2. `uv run python scripts/find_merged_people.py --people <folder>` rewrites `inventory/corrections/openstates_joined_people.csv`.
   It only reads the database, and needs a few minutes while loads run.
3. Work through the rows with `status: review`, then `likely` (the source was only matched by name and state), and stop when every row is
   confirmed or has a reason that only the operator can settle:
   - Find a source other than OpenStates that gives **both** offices for one person: the legislature's or office's own page, then Wikidata
     (ask for all names in one SPARQL query), then Ballotpedia.
   - Two people of that name in that state, or Jr., Sr. or a number in the name: read both biographies. Different birth years mean two people.
   - Put `openstates_id,source,how` in a CSV, with `read` only for a page you opened and read, otherwise `matched`, and run the tool again with `--outside <csv>`.
4. If the publisher has not joined them but the evidence is clear, add one `same_person` entry to `inventory/identity_exceptions.yaml`. Add
   `different_person` when they are two.

Joining on the live database (`research-db apply-corrections`) folds one person record into another and is hard to undo. It needs the operator's
yes for the newly confirmed rows, a second run of the tool with `--check`, a `--dry-run`, and no load running on those tables. Afterwards rebuild the `mart` tables that hold people.

## Done when

- `uv run pytest tests/test_corrections.py` passes, and a second run of the tool with `--check` exits 0.
- The pull request says how many records were confirmed, how many wait, and why.
