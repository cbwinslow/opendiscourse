# Linking the state bills to ours writes each link once

2027-01-01, CLO-329, issue 444. No schema change beyond `f4a8c2d6b735`.

In the trial on the real files the last step of `load-openstates-bill-records`, one update of 1.5 million rows with three indexes, ran for over 48 minutes in a database with 128 MB of memory. All links are now
worked out first and written in one pass; a first load drops the indexes and builds them once, as the rest of the loader does. Later loads write only links that changed.

Trial on the real files (three months, a database with 128 MB of memory on a busy server): 1,578,590 of 1,578,590 published bills linked, none to another session, both checks empty; only the 43 Illinois amendments
share a bill. The new step gives the same counts in 13 minutes, 40 seconds when nothing changed. A full second run wrote nothing and took 6 minutes.
