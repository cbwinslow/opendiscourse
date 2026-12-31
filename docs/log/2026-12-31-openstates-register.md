# Every field about people and bodies in the OpenStates files has a column

2026-12-31, Linear CLO-329, issue 444. Schema changed: migration `a7d3e9f1c846` adds `core.openstates_jurisdiction`, `_division`, `_organization`, `_post`, `_person` and `_person_identifier`.

- `research-db load-openstates-register` fills them from every kept month with the loader that votes and bills use; the monthly update runs it. The shared tables (`core.person`, `core.organization`, `core.post`) are unchanged.
- Before this, the body that a committee belongs to, the dates of the records and five of the seven parts of a district number were not stored, and city and county bodies were mostly missing.
- Of the published OpenStates tables with research content, only `opencivicdata_searchablebill` (the text of bills) is still not loaded.
- Tried on the three real files in a test database: 5 minutes, and `openstates-register-complete` passes. December has 1,877 jurisdictions (1,818 of them municipalities), 193,807 divisions, 5,094 organizations, 7,657 seats, 22,722 people and 35,933 personal numbers. No seat, personal number or parent points at a missing row. 82 people and 28 bodies of July are gone in December and stay, marked with that month.
- Not loaded into the live database yet when this was written.
