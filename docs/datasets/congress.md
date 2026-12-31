# Congress: members, bills, votes, committees

Every U.S. Senator and Representative, the bills they sponsored and how they voted. Everything about a person hangs on the BioGuide number, Congress's own identifier.

| Table | One row is | Load with |
|---|---|---|
| `core.person`, `core.person_identifier` | a person; one of their identifiers (`bioguide`, `fec`, `icpsr`, `lis` and others) | `load-legislators` |
| `core.membership`, `core.post` | a term in a seat, with dates; the seat | `load-legislators` |
| `core.bill` | a bill; `jurisdiction = 'us'` for Congress, two letters for a state | `sync-billstatus` (2003 on), `sync-congress-bills` (earlier) |
| `core.bill_action`, `bill_sponsorship`, `bill_committee`, `bill_subject`, `bill_summary`, `bill_law`, `bill_amendment`, `bill_related_bill`, `bill_cbo_cost_estimate` | one of each, per bill | same |
| `core.roll_call` | a recorded vote with its question, result and totals | `sync-votes` |
| `fact.member_vote` | how one person voted in it | `sync-votes`, `load-early-house-votes` (1990-2002) |
| `core.bill_amendment`, with `amendment_action`, `amendment_cosponsor`, `amendment_text` (where it is printed in the Congressional Record) | an amendment offered to a bill, 1981 on | `sync-executive-business amendment` through 2002, and since then for those to treaties; bill files for the rest, and `sync-executive-business amendment-text` for the texts |
| `core.amendment_words` | the words of a Senate amendment, 1995 on | `load-amendment-words` |
| `core.nomination`, with `nomination_position`, `nominee`, `nomination_action`, `nomination_committee`, `nomination_hearing` | a nomination by the President, or one part of a divided one, 1981 on | `sync-executive-business nomination` |
| `core.treaty`, with `treaty_title`, `treaty_action`, `treaty_committee` | a treaty, or one lettered part, 1949 on | `sync-executive-business treaty` |
| `core.committee`, `core.committee_assignment` | a committee; a current seat on it | `sync-committee-membership` |
| `core.voteview_member`, `voteview_roll_call`, `voteview_party` | Voteview's scores and index, 1789 on | `sync-voteview` |

Ready-made summaries: `mart.mart_member_overview` (a career), `mart.mart_member_voting_profile` and `mart.mart_member_legislative_profile` (per Congress),
`mart.mart_member_vote_history` (every vote), `mart.mart_bill_overview`, `mart.mart_roll_call_results`.
How far bills got, since 1973: `mart.mart_federal_bill_progress` (each bill), `mart.mart_policy_area_progress` (each topic), `mart.mart_member_bill_progress` (each sponsor). `mart.mart_member_report_card` holds the approved measures of a member's Congress beside the middle member of the same party ([definitions](../research/2026-12-29-member-report-card-measures.md)); `research-db member-report` prints them. They are as fresh as the last `research-db build-marts`.

Everything that happened to one bill, in order (state bills too), is `mart.mart_bill_timeline`. Name one bill; over all bills it is slow:

```sql
SELECT occurred_on, kind, description, result, yea_total, nay_total FROM mart.mart_bill_timeline
WHERE jurisdiction = 'us' AND legislative_session = '117' AND bill_type = 'hr' AND bill_number = '5376' AND NOT is_repeat
ORDER BY occurred_on, kind_order, step_order;
```

**Coverage.** Votes since 1989 (Senate) and 1990 (House). Bills with full detail since 2003, and 1999-2002 from Congress.gov; 1973-1998 is being loaded (December 2026).

## Joins
- Congress number: `legislative_session` holds it as text (`'119'`).
- Vote to bill: `core.roll_call.bill_id`, set by `link-vote-bills`. Nominations, treaties and elections of a Speaker have no bill.
- Vote to amendment: `mart.mart_amendment_votes`. The amendment's own record names the roll call, in a field or, for 78 votes, only in the action's text (used only when the printed tally equals the recorded one). Held from the 105th Congress on: 99% of the votes on amendments lead to theirs. An amendment changes a bill (`bill_id`) or a treaty (`treaty_congress`, `treaty_number`).
- Senate vote to nomination or treaty: `mart.mart_senate_executive_votes`. The vote's `document_number` is the nomination's `citation` without `PN`.
- Person: `core.person_identifier` with `namespace = 'bioguide'`. **Never join people by name.**

## Traps
- **`core.amendment_words` can hold more than one text of an amendment.** Entry 1 is the best one: the Senate's own list ("SA 396") stands before a copy in the debate. A further entry is a copy that differs, or a second version.
  `doubtful` marks a text that may run on into the next amendment (41 of 12,743 for 1995-2002, most of them harmless). `shared_with` above 0 means the text was printed once for that many other amendments too. A row without words was looked for and not found (about 1% for 1995-2002). House amendments are not in the table: the Record prints another number for them.
- **`core.bill`, `core.roll_call` and `fact.member_vote` also hold the state legislatures** ([OpenStates guide](openstates.md)). Always filter `jurisdiction = 'us'`.
- **`chamber`** is `house` or `senate` for Congress, `lower` or `upper` for states.
- **A Speaker seldom votes**, so a Speaker's vote count and attendance do not compare with other members'.
- **Kinds of vote** (`vote_kind`: passage, amendment, procedural, nomination and others) are our own sorting by `classify-votes`, not the publisher's.
- **Party agreement** in the voting profile compares a member with the majority of their party. It says nothing about why they voted so.
- **`position`** is `yes`, `no`, `not voting` or `other`; the printed word (Yea, Aye, Present, Guilty) is in `position_raw`.
- **Nominees are names as printed**, not joined to people. Military lists hold thousands of names in one nomination, so count `core.nominee`, not `core.nomination`.
- **Nomination and treaty actions** are in the published order, newest first (`entry`). `authority_date` is a date of Congress.gov's own records, not of the nomination.
- **Party and state can change.** `party_at_vote` and `state_at_vote` are those of the day.
- **Voteview scores are estimates by political scientists**, not facts of record. Cite: Lewis, Poole, Rosenthal, Boche, Rudkin and Sonnet, *Voteview*, <https://voteview.com/>.

## Known gaps
- Committee seats are the current ones only; there is no history of assignments.
- House votes of 1989 and all votes before that are in Voteview's index only, without positions.

## Examples
```sql
-- The latest laws of a Congress
SELECT b.bill_type, b.bill_number, b.title, l.law_number, b.latest_action_date
FROM core.bill b JOIN core.bill_law l USING (bill_id)
WHERE b.jurisdiction = 'us' AND b.legislative_session = '118' ORDER BY b.latest_action_date DESC LIMIT 5;

-- Votes on passage, with their bill
SELECT r.chamber, r.roll_number, r.question, r.vote_result, r.yea_total, r.nay_total, b.bill_type, b.bill_number
FROM core.roll_call r LEFT JOIN core.bill b USING (bill_id)
WHERE r.jurisdiction = 'us' AND r.legislative_session = '119' AND r.vote_kind = 'passage' ORDER BY r.occurred_at DESC LIMIT 5;

-- One member, Congress by Congress
SELECT legislative_session, chamber, total_recorded_votes, attendance_rate, split_party_agreement_rate
FROM mart.mart_member_voting_profile WHERE bioguide_id = 'P000197' ORDER BY legislative_session::int DESC;
```

Field lists: [House votes](../../inventory/fields/congress.house_votes.yaml), [Senate votes](../../inventory/fields/congress.senate_votes.yaml),
[bills since 2003](../../inventory/fields/congress.govinfo_billstatus.yaml), [earlier bills](../../inventory/fields/congress.congress_gov_bills.yaml),
[Voteview](../../inventory/fields/congress.voteview.yaml), [legislators](../../inventory/fields/congress.legislators.yaml).
