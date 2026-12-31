# Every field about people and bodies in the OpenStates files has a column

2026-12-31, Linear CLO-329, issue 444. Schema changed: migration `a7d3e9f1c846` adds `core.openstates_jurisdiction`, `_division`, `_organization`, `_post`, `_person` and `_person_identifier`.

- `research-db load-openstates-register` fills them from every kept month with the loader that votes and bills use; the monthly update runs it. The shared tables (`core.person`, `core.organization`, `core.post`) are unchanged.
- Before this, the body that a committee belongs to, the dates of the records and five of the seven parts of a district number were not stored, and city and county bodies were mostly missing.
- Of the published OpenStates tables with research content, only `opencivicdata_searchablebill` (the text of bills) is still not loaded.
- Not run on the real files yet when this was written.
