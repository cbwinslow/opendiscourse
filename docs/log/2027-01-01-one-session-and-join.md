# One building session, and the 52 double politicians are joined

2027-01-01, CLO-368 and CLO-319. No schema change.

- **One session.** The operator ended the work of the other sessions: they waited on each other and used the week's limit. Their timers and
  background tasks are stopped, and their open work is in `docs/TAKEOVER-PLAN.md`, which is now short. The old text is in `docs/archive/`.
- **Joined in the live database at 09:39 UTC** with `research-db apply-corrections`, after a rehearsal that gave the same result: 56 records joined into 52 people, and one
  entry (Stutzman) was joined before. People: 33,147 before, 33,091 after. The rows of votes, sponsorships, seats, links and numbers of these people
  are as many as before, and no birthday or gender was lost. The check `confirmed-doubles-joined` passes.
- **Taking it back:** `ingest.person_merge.duplicate_record` holds each old record. The votes, sponsorships and other rows of each old and kept record were saved before
  the join in `meta/od-watch/double-politicians/undo-2027-01-01/` on the operator's server.
- `mart_state_member_voting_profile` was the only report table that held joined records, so only that one was rebuilt.
- The Congress refresh was still running, adding federal votes. Those join on other numbers, so they did not touch these people.
