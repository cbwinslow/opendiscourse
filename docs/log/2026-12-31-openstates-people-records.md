# Offices, names, pages and contact offices of state and local officials can be loaded

2026-12-31, issue 444, `CLO-329`; migration `b4e9c2d7f135`, [ADR 0017](../adr/0017-openstates-records-from-the-file.md). Not loaded live yet.

- `research-db load-openstates-people-records` reads five more OpenStates tables from every monthly file we keep into `core.openstates_membership`, `_person_name`, `_person_link`, `_person_source` and `_person_office`. The monthly refresh runs it.
- Full trial with the files of July, October and December: 112,948 seats, 36,378 names, 46,026 links, 101,897 sources and 16,677 offices, each month equal to its file. October repeats July.
- December dropped or renumbered 21,937 seats, so older records stay with `still_published = false`.
- 3,803 seats have no person of ours: the publisher names none, we do not hold the person, or it is one of the 53 undecided pairs. A seat that only an undecided number names stays without a person, unless our first file already named that number.
- The seats of 18 people lost their person in December and keep the one named in July. 15 of these names exist again under a new number, which may be more double records. Nobody was merged.
- After that trial one rule changed: the fallback for undecided numbers takes only what the first file printed. It has a test; the full trial was not repeated with it.
