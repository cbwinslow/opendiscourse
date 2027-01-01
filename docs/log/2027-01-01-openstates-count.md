# Counting the OpenStates rows per bill takes two minutes, not hours

2027-01-01, CLO-363. No schema change.

`promote-openstates --older-copies-only` asked the OpenStates database for the number of steps per bill. Read through a foreign table, such a grouped question is answered in index order, one page of a
3 GB table at a time; it had run 40 minutes when stopped. The rows are now read straight through and counted in our database: 13,401,186 steps of 1,539,141 bills in 2 minutes.
