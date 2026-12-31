# A new monthly OpenStates file takes the place of the older one in state bill actions and sponsors

2026-12-31, CLO-363. No schema change. Live tables are cleaned by `promote-openstates --older-copies-only`, which loads nothing (a full load took 11 hours on 2026-12-29); until then the counts below stand.

- `promote-openstates` added every file beside the older ones. With July and December 2026 loaded, nearly every state action and sponsor was held twice: Delaware's 153rd session had 13,570 actions for 7,035 published. Federal bills were not affected.
- Compared on up to 400 bills in each of six states: the publisher gives many unchanged records a new number each month, so numbers cannot tell copies apart. What only July has is mostly corrected wording ("Page 4862" added) or a corrected sponsor; no bill lost its actions.
- Older rows are replaced, as `supersede_bill_children.sql` does for federal bills: in the same transaction for one state, and in one pass at the end of `--all-states` (looking up bills one by one took 40 ms each on the busy live server, 17 hours for 1.5 million). A bill that left the publication keeps its last rows. Every version stays in the kept monthly files; a table with the history of actions and sponsors follows (issue 444).
- The publisher lists 43 Illinois amendments of the 102nd session twice ("HJR CA3", "HJRCA 3"; same title and first date). A step or sponsor printed under both is now stored once.
- An older file is refused when a newer one is loaded.
- `--older-copies-only` removes a state's older rows only when every bill holds all actions of the newest file, and a sponsor where the file has one; other states are left alone and named.
- New check `state-bill-actions-and-sponsors-held-once`.
- Not changed: roll calls are kept by the publisher's number, so a renumbered vote can stay beside its older record (Illinois 104th: 10,133 held, 10,128 published).
