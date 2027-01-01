# State bills are kept with every published field, and each published bill is joined with ours

2026-12-31, CLO-329, issue 444. Schema: migration `f4a8c2d6b735`, five tables, two views changed. Live after `load-openstates-bill-records`.

- `core.openstates_bill`, `core.openstates_bill_action`, `core.openstates_bill_sponsorship`, `core.openstates_bill_document` and `core.openstates_session` hold every column of the publisher's tables from every kept month, also rows that a later month left out.
- The link: the publisher's number, else legislature, session, type and number as `promote-openstates` reads them. In the December file 73,951 of 1,578,590 bills have no number of the publisher in `core.bill`: 73,908 federal bills, which we hold from Congress.gov, and 43 Illinois amendments that are listed twice.
- **Correction** to `2026-12-31-openstates-events.md`: the 41,839 bills on agendas that it calls "not held" are held. Only the link was missing, and the views now go through `core.openstates_bill`.
- `core.bill_action` and `core.bill_sponsorship` keep the shape shared with federal bills. To count what the newest month publishes, use the new tables where `gone_month` is empty.
- Still to do: the same for jurisdictions, divisions, organizations, posts and people, and the text of bills.
