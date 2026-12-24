# Lobbying filings (Senate, Lobbying Disclosure Act)

Every report that lobbying firms and organizations have filed since 1999: who lobbied, for whom, on what, and for how much.

- **Load:** `research-db load-senate-lda --year 2026 --full-year`. It compares each posting day with the publisher's count and reads short days again.
- **Where:** `core.document` with `document_type = 'senate_lda_filing'`, the whole filing in `metadata`. Read `mart.mart_lobbying_filings` (one row per filing) and
  `mart.mart_lobbying_bill_links` (one row per bill named in a filing).
- **Firms and clients** are organizations with the Senate's own numbers (`senate_lda_registrant`, `senate_lda_client`).

## Traps
- **Do not add income and expenses.** A firm reports income from a client; an organization that lobbies for itself reports expenses. Adding both, or a report and its amendment, counts money twice.
- **Amendments and closing reports are separate filings.** Look at `filing_type` before adding up.
- **The period changed:** half-years until 2007, quarters from 2008.
- **Bill links are estimates** (`reliability_tier`). The number is read from free text and the Congress is taken from the filing year. Rows without a match stay, with `bill_link_status`.
- **One client can have several numbers**, one per firm that registered it. Equal names are not proof of one organization.
- **Lobbyists' names are not linked to anyone.**
- `mart.mart_lobbying_filings` is a view over a very large table: filter by organization, or expect a whole year to take minutes.

## Known gaps
Some filings of 1999-2006 and 2008 were missed by the first load and are being read again (December 2026).

[Field list](../../inventory/fields/senate.lda_lobbying.yaml), [charter](../../inventory/charters/senate.lda_lobbying.yaml).
