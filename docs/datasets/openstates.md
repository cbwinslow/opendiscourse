# State legislatures (OpenStates)

Bills, actions, sponsors, votes and legislators of the states, DC and Puerto Rico, from the monthly public database copy of the OpenStates project.

- **Same tables as Congress:** `core.bill`, `core.bill_action`, `core.bill_sponsorship`, `core.roll_call`, `fact.member_vote`, `core.person`. `jurisdiction` is the two-letter state in lower case.
- **How it arrives:** the copy is restored into a separate database, `openstates`, and read from there. We never write to it.
  `research-db refresh-openstates` downloads the newest month, restores it beside the active copy, compares the two, switches and promotes the rows
  ([how it works](../openstates-snapshot-refresh.md)). `research-db build` does not include it yet.
- **People** are linked by OpenStates' own number (`namespace = 'ocd'`), never by name. `mart.mart_state_member_voting_profile` summarizes a legislator per session.

## Traps
- **States differ.** Bill types, sessions and what counts as a recorded vote are each state's own. Compare within a state, or read its rules first.
- **Votes are uneven.** Some states publish few or no votes by name, so a missing vote is not an absence.
- **`legislative_session` is a name**, such as `2026` or `2025A`, not a number that sorts across states.
- **OpenStates is a non-government project** that collects from official sites. Go to the state's own page before quoting a detail.

## Example
```sql
SELECT legislative_session, bill_type, bill_number, title FROM core.bill
WHERE jurisdiction = 'md' ORDER BY introduced_date DESC NULLS LAST LIMIT 5;
```

[Field list](../../inventory/fields/openstates.dump.yaml), covering every column of the copy.
