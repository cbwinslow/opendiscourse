# Details of state bills that nothing stored are ready to load

2026-12-31, CLO-329, issue 444. Schema: migration `d8b3f6a1e524`, nine tables.

- Tried on a copy with the three kept monthly files (July, October, December 2026), together with the events. `openstates-bill-details-complete` passes: every row is held as published.
- December holds 571,534 abstracts, 257,754 other numbers, 2,436,971 sources, 160,818 other titles, 2,814,251 versions with 3,663,588 links to their texts, 1,034,467 links to documents, 388,872 related bills and 833,477 people and organizations named in actions.
- Rows that a later month leaves out are kept and marked with that month.
- The texts themselves are not in these tables; the links lead to them. OpenStates' own search texts are the next step of issue 444.
- 88,156 of the 2,814,251 versions belong to a bill that we do not hold yet; they are stored with the publisher's bill number, and the missing bills are still to be traced.
