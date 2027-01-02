# State legislatures (OpenStates)

Bills, actions, sponsors, votes and legislators of the states, DC and Puerto Rico, from the monthly public database copy of the OpenStates project.

- **Same tables as Congress:** `core.bill`, `core.bill_action`, `core.bill_sponsorship`, `core.roll_call`, `fact.member_vote`, `core.person`. `jurisdiction` is the two-letter state in lower case.
- **How it arrives:** the copy is restored into a separate database, `openstates`, and read from there. We never write to it.
  `research-db refresh-openstates` downloads the newest month, restores it beside the active copy, compares the two, switches and promotes the rows
  ([how it works](../openstates-snapshot-refresh.md)). `research-db build` does not include it yet.
- **People** are linked by OpenStates' own number (`namespace = 'ocd'`), never by name. `mart.mart_state_member_voting_profile` summarizes a legislator per session.

## Offices, names and contacts of people
`research-db load-openstates-people-records` reads them from every monthly file we keep ([why](../adr/0017-openstates-records-from-the-file.md)); `refresh-openstates` runs it.
`research-db relink-openstates-people-records` points these records at our people again, by OpenStates number only, after people were added or merged. It is idempotent and reports filled, cleared and reassigned links for each table; it does not create people or use names.

| Table | Holds |
|---|---|
| `core.openstates_membership` | Seats, state offices, mayors, parties and committees of a person, with dates where the publisher has them |
| `core.openstates_person_name` | Other names |
| `core.openstates_person_link`, `core.openstates_person_source` | Web pages of a person, and pages the publisher read |
| `core.openstates_person_office` | Public addresses and telephone numbers |

- `still_published` is false for a record that the newest file no longer has. A seat can have been renumbered, so do not count both.
- Two thirds of the seats have no date, mostly committees and parties. An empty date is unknown, not "still in office".
- `person_id` is empty when the publisher names no person, we do not hold the person, or two people were joined and nobody has decided yet.

```sql
SELECT organization_name, post_role, post_label, start_date, end_date FROM core.openstates_membership
WHERE person_name = 'Mike Dunleavy' AND organization_type <> 'party' ORDER BY start_date;
```

## Every vote as published
`research-db load-openstates-vote-records` stores each printed vote, also the roughly one in five where OpenStates prints a name but identifies no person.

| Table | Holds |
|---|---|
| `core.openstates_vote_detail` (view: start here) | Each vote with the printed name, our person and our roll call where known |
| `core.openstates_vote`, `core.openstates_vote_event` | The votes and the events they belong to, as published |
| `core.openstates_vote_count`, `core.openstates_vote_source` | The totals that the state printed, and the pages read |

- **For the votes of today, filter on `gone_month IS NULL`.** Votes that a later file dropped stay, and an event can return under new numbers.
- `person_id` is found by OpenStates' number, never by name. Empty means unknown: read `voter_name`, and remember that two members can share a last name.
- `fact.member_vote` holds only votes of known persons, one for each roll call. To add up a roll call, use these tables and compare with the printed totals.

```sql
SELECT voter_name, option, person_id IS NOT NULL AS known FROM core.openstates_vote_detail
WHERE roll_call_id = '…' AND gone_month IS NULL ORDER BY voter_name;
```

## People and bodies as published
`research-db load-openstates-register` stores six tables with every published field, from every kept month:

| Table | Holds |
|---|---|
| `core.openstates_jurisdiction`, `core.openstates_division` | States, counties and cities with a legislature or council; districts and other areas by their Open Civic Data number |
| `core.openstates_organization`, `core.openstates_post` | Chambers, committees and offices with the body they belong to (`parent_ocd_id`); seats with their district |
| `core.openstates_person`, `core.openstates_person_identifier` | People as printed; their numbers elsewhere, such as BioGuide |

- `core.person`, `core.organization` and `core.post` are the tables to research with: there a person is one record across federal and state data. Join a published person with `core.person_identifier.external_id = 'ocd-person/' || person_number`.
- City and county bodies and their people are in these tables, and most of them are not in the shared ones yet.
- The last bill and people updates of a legislature change every month; only the newest is held.

## Bills in every month
`research-db load-openstates-bill-records` stores bills as published, from every kept month:

| Table | Holds |
|---|---|
| `core.openstates_bill` | Every published field of a bill, and our `bill_id`. Two published bills can be one of ours |
| `core.openstates_bill_action`, `core.openstates_bill_sponsorship`, `core.openstates_bill_document` | Steps, sponsors and papers, also those that a later month left out |
| `core.openstates_session` | Sessions with their dates |

- A row that a later month left out has a `gone_month`. That can be a withdrawn sponsor, a corrected wording, or only a new number for the same step: compare the words before you call it a change.
- To count what the newest month publishes, keep the rows where `gone_month` is empty.
- `core.bill_action` and `core.bill_sponsorship` hold steps and sponsors in the shape shared with federal bills.

## Details of bills
`research-db load-openstates-bill-details` stores what the publisher lists for each bill, as published:

| Table | Holds |
|---|---|
| `core.openstates_bill_version_detail` (view) | Versions of a bill's text with the address of each web copy, and our `bill_id` |
| `core.openstates_bill_abstract`, `core.openstates_bill_title`, `core.openstates_bill_identifier` | Summaries, other titles and other numbers |
| `core.openstates_bill_relation` | Companion, replaced and earlier bills. `related_bill_number` is empty where the publisher found no bill; then only the printed number says which it is |
| `core.openstates_bill_source`, `core.openstates_bill_document_link` | Pages the publisher read, and web copies of other papers such as fiscal notes |
| `core.openstates_bill_action_entity` | Committees and people whom an action names |

- **Joining:** `bill_number` is that of `core.openstates_bill`, which has our `bill_id`; this also finds federal bills. For the rows of today, filter on `gone_month IS NULL`.
- The version tables hold addresses, not words; the words are in the next section. A state may have moved the page since.

## The wording of bills
`research-db load-openstates-bill-texts` stores `core.openstates_bill_text`: the words that the publisher read from one version of each bill, for all states.
`core.openstates_bill_text_detail` adds the state, session, number, our `bill_id`, the version and its web address.

- One version per bill, chosen by the publisher. `version` names it; it need not be the last or the enacted one. The state's own page is the authority.
- `is_error` marks a text the publisher could not read: `body` is then empty. That says nothing about the bill.
- The words come from PDF and web pages: line numbers, page headings and struck-out passages may be mixed in.
- A changed text holds the newest month's words. Earlier words are only in the kept file of that month.
- The publisher's `search_vector` is not stored; it is an index of the same words. Searching `body` with `LIKE` reads the whole table: choose a state and session first.

## Traps
- **States differ.** Bill types, sessions and what counts as a recorded vote are each state's own. Compare within a state, or read its rules first.
- **Votes are uneven.** Some states publish few or no votes by name, so a missing vote is not an absence.
- **`legislative_session` is a name**, such as `2026` or `2025A`, not a number that sorts across states.
- **OpenStates is a non-government project** that collects from official sites. Go to the state's own page before quoting a detail.

## Example
```sql
SELECT legislative_session, bill_type, bill_number, title FROM core.bill
WHERE jurisdiction = 'md' ORDER BY introduced_date DESC NULLS LAST LIMIT 5;
```

## Hearings and other events
`research-db load-openstates-events` stores committee meetings, floor sessions and other events since 2018, as published:

| Table | Holds |
|---|---|
| `core.openstates_event_bill` (view) | Bills on an agenda, with the event, its time and place, and our `bill_id` |
| `core.openstates_event`, `core.openstates_event_location` | Events; the places they are held |
| `core.openstates_event_agenda_item`, `core.openstates_event_agenda_entity` | Items of an agenda; the bills, groups and people an item names |
| `core.openstates_event_participant` | Hosts, members and speakers. Most are a printed name only, and we match nobody by name |
| `core.openstates_event_document`, `core.openstates_event_media`, `core.openstates_event_agenda_media` | Web addresses of papers and recordings |

- `deleted` is the publisher's own mark and most events carry it, also ones that took place. It does not mean cancelled; `status` says that.
- Times are printed with their offset, and some events print only a day. A few years are misprints, such as 3021, and are kept as printed.
- About one bill in nine on an agenda has no number of the publisher, only the printed name.

## Actions and sponsors: the newest month only
`core.bill_action`, `core.bill_sponsorship` and `core.bill_document` hold a state bill as the newest monthly file prints it; loading a month replaces the one before.
`research-db promote-openstates --older-copies-only` removes copies that earlier loads left, after proving that each bill holds everything of the newest file.

## Not loaded
All 38 tables with legislative data are loaded ([issue 444](https://github.com/cbwinslow/opendiscourse/issues/444)).
