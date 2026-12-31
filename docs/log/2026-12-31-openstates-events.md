# State hearings and other events can be loaded, with the bills on their agendas

2026-12-31, CLO-329, issue 444. Schema changes: migration `e1c7d4b9a352`, eight tables `core.openstates_event*` and the view `core.openstates_event_bill`.

- `research-db load-openstates-events` stores every published column of the eight event tables in the monthly OpenStates files.
- The December file has 196,730 events, 564,375 agenda items, 772,156 bills, groups and people on agendas, 864,307 participants and 466,347 papers.
- 665,288 of 746,891 bills on agendas carry the publisher's bill number. The others are kept as printed; nobody and nothing is matched by name.
- Tried on a copy with the three kept monthly files (July, October, December 2026): 805 seconds, 11 seconds when nothing is new. `openstates-events-complete` passes.
- 41,839 of the 665,288 numbers belong to a bill that we do not hold; those bills are still to be traced.
