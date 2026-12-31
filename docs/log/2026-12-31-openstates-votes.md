# Every state vote is stored as published, also those that name the voter only in print

2026-12-31, CLO-329, issue 444. Schema: migration `c7a2e5f9d413`, four tables and one view (`core.openstates_vote_event`, `_vote`, `_vote_count`, `_vote_source`, `_vote_detail`).

- Tried on a copy with the three kept monthly files (July, October, December 2026). December: 1,214,981 vote events, 54,092,495 single votes, 3,982,279 totals and 1,266,786 sources, all stored as published. `openstates-votes-complete` passes.
- OpenStates gives many votes a new number between months: 4,337,609 of October's votes are gone in December and 5,204,347 are new. Rows that are gone stay, marked with the month (`gone_month`).
- 1,214,651 of December's events point at one of our roll calls, 330 do not yet. Every roll call we took from OpenStates has its event.
- Time: 3 hours 47 minutes for three files on a busy server, 29 seconds when nothing is new. A first try was stopped after almost five hours: it kept every index up to date vote by vote, 360 a second. From a million written rows on, the indexes are now dropped and built again in the same transaction; other queries on that table wait meanwhile.
- Size of the four tables without indexes: 8.4 GB.
- A monthly file may be loaded late: a row holds the values of the last month that has it, and the result is the same in every order of loading (tested with 24 orders of four made-up months). The trial loaded oldest first, before this was corrected; that order was right already.
- When the publisher replaces the file of a loaded month, that month and all before it are read again, newest first: only the earlier files know the values of a vote that the new file leaves out. A repair that was stopped goes on at the next start. A test plays 40 random histories of late files, replaced files and stops, and compares every vote and its former voter with the files.
- Known limit: a vote keeps one former voter number. Where a month printed no number between two months with the same number, an older, different number may not be kept. The monthly files keep it.
