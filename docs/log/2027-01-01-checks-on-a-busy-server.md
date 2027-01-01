# A daily check that runs out of time is tried once more

2027-01-01. No schema change.

- `amendments-listed-are-held`, `govinfo-packages-complete` and `laws-one-bill-per-law` were reported as "could not run" on 2027-01-01. All three passed on earlier days, in 0 to 28 seconds;
  that morning several loads used the same disk. `check-data` now repeats a quick check that reaches its 60 seconds once, with 10 minutes, before it reports it.
- The message then says how long it waited and which command repeats it.
