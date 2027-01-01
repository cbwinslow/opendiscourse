# Corrections are applied by a command, a build step and the monthly refresh

2027-01-01, CLO-368. Migration `a7e3c5d9b148` adds `core.known_error`, `core.person_double` and `ingest.person_merge.duplicate_record`.

- `research-db apply-corrections` joins the confirmed rows of `inventory/corrections/openstates_joined_people.csv` and stores both files as tables.
- A join keeps the whole joined record and fills a missing birthday or gender. Before, these were lost.
- Rehearsed on a private test database with the real records: 108 records became 52 people; 131,672 votes, 18,048 sponsorships and
  every other linked row were kept; a second run changed nothing.
- None of the joined numbers is in the newest OpenStates file, and each kept number is, so a refresh does not bring the doubles back.
