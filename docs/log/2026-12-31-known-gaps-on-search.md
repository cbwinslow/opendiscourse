# The search page says which bills and amendments are known to be missing

2026-12-31, `CLO-330` and `CLO-331`; no schema change.

- Under the results of a search that covers bills, the explorer lists what the last run of `bills-numbered-without-gap` and `amendments-listed-are-held` found missing, by Congress and kind, with the date of the check.
- The page of a bill we do not hold says so too, when bills of its Congress and kind are known to be missing.
- Nothing is written by hand: once the records are loaded and the checks pass, the notice is gone. It is as old as the last check, which runs weekly.
- `/api/search` and the search tool for AI assistants return the same sentences as `known_gaps`.
