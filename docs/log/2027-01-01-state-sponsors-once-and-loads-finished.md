# State sponsors stand once, and the loads of January 1 are complete

2027-01-01. CLO-363, CLO-329, CLO-327, CLO-359, CLO-368. No schema change. Follows [the note on copies and votes](2027-01-01-state-copies-removed-votes-filled.md).

- **Sponsors.** The corrected loader (#495) read the 12 states once more and removed 5,628 entries of an earlier reading. 5,627 had a linked twin made from
  the same source record. The other is the publisher's own repeat: New Jersey lists Joseph P. Cryan twice as main sponsor of one bill, and the bill holds
  them once. `state-bill-actions-and-sponsors-held-once` passes.
- **State bills:** 1,578,590 loaded and linked; `openstates-bill-details-complete` and `openstates-bills-joined` pass.
- **State people and bodies:** `openstates-register-complete` passes.
- **2020 census of the islands:** American Samoa 584 tables, Guam 610, Northern Mariana Islands 609, U.S. Virgin Islands 631, as many as Census lists;
  `census-tables-complete` and `census-islands-add-up` pass.
- **EPA toxic releases:** 39 reporting years, 1987-2025, 19,723,736 rows, 45 GB; the four `epa-tri-*` checks pass. The charter is `active`. Still unverified:
  the licence page, and in which year each chemical and industry was added.
- **Checks that had failed or timed out.** Run again on a quiet server, these pass: `laws-numbered-without-gap`, `laws-of-bills-have-text`,
  `laws-one-bill-per-law`, `amendments-listed-are-held`, `govinfo-packages-complete`.

Not done: `trades-after-filing`, `unemployment-adds-up` and `us-code-titles-absent` still fail on what the publisher printed. The daily refresh of laws has only
been run by hand so far.
