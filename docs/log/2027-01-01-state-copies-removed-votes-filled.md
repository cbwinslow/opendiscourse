# State bill steps are held once, and the votes of 41 joined legislators are complete

2027-01-01. CLO-363, CLO-329. No schema change.

- **Older copies removed.** `promote-openstates --older-copies-only` proved all 54 jurisdictions and removed the July file's copies: 13,061,823 steps,
  6,499,977 sponsors and 25,380 links to papers no longer listed. Every version stays in `core.openstates_bill_action` and
  `core.openstates_bill_sponsorship`, and the dump files are kept.
- **Votes filled in.** The loader skips a person's votes while two records claim the person's OpenStates number. 41 people in that position had 115,619
  published votes, of which 3,928 were missing (15 people, 12 states). After they were joined, the 12 states were loaded again
  (al, ar, ct, fl, hi, il, md, mo, mt, nh, nj, oh): 0 are missing now. 33 legislators compared who never had two records: 0 of 89,699 missing.
- **A fault this showed.** A sponsor is stored under its record number until the person is known, and under the person afterwards. Loading the same file again
  added the linked entry and left the earlier one: 5,627 entries in those 12 states, each with a twin made from the same source record.
  `state-bill-actions-and-sponsors-held-once` caught it. The loader now removes what an earlier reading of the same file left under another key.
- **Not done when this was written:** the 12 states still hold the 5,627 entries until the corrected loader has read them once more.

Checked: the new test fails without the change and passes with it; `tests/test_openstates_promote.py` 15 passed.
