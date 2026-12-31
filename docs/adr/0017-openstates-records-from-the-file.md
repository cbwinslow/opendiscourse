# 0017: Load the rest of the OpenStates copy as published, from the monthly file

Status: accepted, 2026-12-31. The operator asked that no field of OpenStates is dropped (issue 444, Linear CLO-329).

## Question
25 of the 38 OpenStates tables with data had no loader. Where do their rows go, and what do we read them from?

## Options
1. **Copy the publisher's schema into ours.** Complete at once, but AD-8 rejects it: researchers would join a web site's internal tables.
2. **Put everything into the shared tables** (`core.membership`, ...). One place for state and federal, but rows would be lost: `core.membership` needs a known person,
   a known organization and a role. Of 91,011 seats of December 2026, 1,850 name no person, legislators have an empty role, and most city governments are not in `core`.
3. **One typed table for each kind of record, as published, with links to our people, organizations and posts where known.** Nothing is lost; a reader joins one more table.

And for reading: through the linked copy (`openstates_source`), which needs more rights for the reader and holds only the newest month, or from the monthly file that we keep.

## Decision
Option 3, read from the file with `pg_restore`. Tables are named `core.openstates_*` and keep the publisher's numbers.

- **Every kept month is read.** The publisher drops records: a fifth of the seats of July 2026 are gone or renumbered in December. They stay here, with
  `first_month`, `last_month` and `still_published`.
- **People are found by OpenStates' number only.** When the publisher joins two people whom we keep apart, a record goes to the person its number named before, or to nobody.
  In December the publisher emptied the person of some seats that July names; they stay with that person, and `person_ocd_id` shows that the newest file names none.
- A load compares each month with the file, column by column, and stores nothing when a value or a count differs.

## Consequences
- A new month needs no extra rights and no restored copy for these tables; reading the 11 GB file takes minutes.
- A renumbered seat appears twice, once as no longer published. For the offices of today, filter on `still_published`.
- Views that join state offices with `core.membership` can follow; the published rows stay the source.
