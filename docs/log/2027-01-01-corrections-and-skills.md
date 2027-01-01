# Corrections to published data have a place in the project

2027-01-01, CLO-368. No schema change, and nothing in the database was changed.

- OpenStates has joined many politicians who have two or three records with us. `scripts/find_merged_people.py` finds them by the publisher's
  numbers and writes `inventory/corrections/openstates_joined_people.csv`: 319 people, of whom 239 are
  confirmed by our own tests and a source other than OpenStates, and 80 wait for review (each row says why). Shawnna Bolick (AZ) is a further one that
  the publisher joined without keeping the old number; she needs one reviewed entry.
- Known errors of publishers are in `inventory/corrections/known_errors.yaml`: 7 entries.
- How corrections reach other users is proposed in ADR 0018. Nobody is joined until the operator agrees and its list of open work is done.
- New skills: `opendiscourse-corrections`, `opendiscourse-study`, `opendiscourse-ship`. `opendiscourse-rebuild` existed but was not linked for Claude.
- The script that merges a pull request after its checks was only on one machine; it is now `scripts/merge_pr.sh`.
