# Relink OpenStates person records by identifier after people are promoted

2027-01-02. Linear CLO-380, GitHub #504; no schema change.

- Added `research-db relink-openstates-people-records` (`openstates_records.relink_people_records()`), which reruns the existing identifier-only `attach()` rule after people are added or merged. It takes the existing OpenStates records load lock and `core.person:identity` lock, runs in one transaction, and reports `filled`, `cleared` and `reassigned` counts per record table. It creates no people and never matches by name.
- Added clone-database tests: a person added after loading fills all five record tables, the second run changes nothing, the CLI prints JSON, and an undecided `multiple_owners` conflict stays NULL. Added a note to `docs/datasets/openstates.md` and corrected the measured figures in `docs/datasets/joins.md`.
- Ran the command on the live database: filled 161 `openstates_person_link` rows and zero clears or reassignments; also filled 275 membership, 33 person-name, 5 office and 288 source links with zero clears. Live `core.openstates_person_link` is now 46,026 held / 45,195 linked / 20,436 distinct people / 831 NULL (6 touch the undecided `ocd-person/355be281-2f88-4108-b894-62c54b67fba3` conflict; all 831 have no current identifier owner, from 810 distinct chosen printed ids).
- Not done: the 831 remaining links stay NULL until local officials are promoted or the conflict is decided; no name matching was added.
- Checked: `uv run pytest -q tests/test_openstates_records.py -k 'relink or person_added_later'` passed (3 tests); `uv run pytest -q tests/test_openstates_records.py` passed (full file); `uv run pytest -q tests/test_cli_names.py` passed; `uv run ruff check src` passed.
