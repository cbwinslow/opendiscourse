# The daily Congress job works out the Congress from the date

2027-01-02. Linear: CLO-319. No schema change.

The daily job asked for the 119th Congress by number. The 120th begins on January 3, 2027, and none of its bills or votes would have been collected.

- `congress_calendar.py` holds the date rules. `refresh-congress` without `--congress` takes the current Congress, and the previous one for the first
  180 days, because its last laws and texts still arrive. `LAST_CONGRESS` and `inventory/build.yaml`'s `this_congress` use the same rule.
- Each Congress has its own run of the steps, the oldest first. A failure stops only that Congress; one in the shared steps (legislators, committees) stops all.
- "Nothing published yet" is now a named result (`not_published_yet`), not an error, and only for the newest Congress: 60 days for bills, bill texts and
  Senate votes, 180 days for laws. After that it is an error again. The publishers state no limit; the numbers are ours.
- Seen on January 2, before the 120th began: GovInfo lists Congresses up to 119; the House has no 2027 index (404); the Senate answers the request for
  the 120/1 vote menu with status 200 and the menu of 119/2, which the reader refused. Congress.gov returns empty lists for the 120th.

Not changed, still written as 119 or as a range that ends there: `member_report.CURRENT_CONGRESS`, `congresshealth.py`, `govbackfill.py`, `govplan.py`,
`peopleload.py`, `repositories/legislation.py` (which session is active), `openstatesstage.py` and `providers/congress.py`. None of them is part of the daily job.
Census and TIGER files of the 119th districts are data about that Congress and stay.

Checked: 1,898 fast tests and 224 database tests of the loaders concerned. The live run for the 120th comes after the merge.
