# Legislative data: what is complete, what is missing, and first findings

Date: 2026-12-29. All figures were read from the live database that day, read only.

## Questions, written before the results were looked at

The unit is a bill that can become law (`hr`, `s`, `hjres`, `sjres`), 93rd to 118th Congress (1973-2024). The 119th is not finished and is left out.
"Became law" means the official action code 36000 or 41000 (added after the results: or a last action that is a law number, because three laws of the 94th Congress have no code). "Other party" compares the party printed beside each name, Democrat or Republican only.

1. What share of introduced bills became law in each Congress? Expectation: it falls over time.
2. Do bills with at least one cosponsor of the other party become law more often than those without? Expectation: yes, in every Congress.
3. Which topics have the highest and lowest shares, 2003-2024? No expectation.
4. How many days pass from introduction to law? Expectation: longer now than in the 1970s.

These describe what happened. They do not show that a cosponsor of the other party *causes* a bill to pass: members choose which bills to join.

## Answers

Source: `mart_federal_bill_progress`, 382,777 federal bills and resolutions, one row each. Counts and shares are *established* (read from official action codes). Reading them as causes is not supported.

| Congress | Bills | Became law | Share | With a cosponsor of the other party: share that became law | Without: share that became law | Median days to law |
|---|---|---|---|---|---|---|
| 93rd (1973-74) | 23,352 | 774 | 3.3% | 5.9% | 2.6% | 213 |
| 96th (1979-80) | 12,581 | 736 | 5.9% | 8.1% | 4.9% | 233 |
| 100th (1987-88) | 9,582 | 761 | 7.9% | 11.5% | 4.6% | 168 |
| 104th (1995-96) | 6,806 | 337 | 5.0% | 6.7% | 3.8% | 163 |
| 108th (2003-04) | 8,621 | 504 | 5.8% | 8.6% | 3.5% | 161 |
| 112th (2011-12) | 10,612 | 284 | 2.7% | 5.5% | 1.4% | 185 |
| 116th (2019-20) | 14,340 | 344 | 2.4% | 4.6% | 0.7% | 300 |
| 118th (2023-24) | 16,565 | 274 | 1.7% | 3.4% | 0.5% | 339 |

1. **Share that became law: the expectation was only partly right.** It rose from 3.3% to a peak of 7.9% in 1987-88 and then fell to 1.7% in 2023-24, the lowest of the 26 Congresses. More bills are introduced and fewer become law.
   **Do not compare the 93rd-95th with later Congresses:** no House bill of those years has more than 34 cosponsors, and from the 96th on there are hundreds. As far as we know the House allowed 25 a bill until 1979 (rule not looked up),
   so the same bill was introduced many times, which makes the count of bills larger and the share smaller.
   Fewer laws does not mean less law: many bills are now passed inside one large bill, which this count cannot see.
2. **Cosponsors of the other party: as expected, in all 26 Congresses.** For 2003-2024 it is 5.9% against 1.4%. Without commemorations (naming post offices and the like) it is still 5.3% against 1.3%, and the direction is the same in 31 of the 32 named
   topics with at least 200 bills; the exception is Economics and Public Finance (7.4% against 7.6%). Part of this could be timing: a bill that moves stays open longer and collects cosponsors on the way (tested the same day: [timing does not explain it](2026-12-29-early-cosponsors-and-passage.md)). A fair test counts only cosponsors who signed before the committee acted. The dates needed are held from the 108th Congress on. Party is known for 99.3% or more of the cosponsors of every Congress.
3. **Topics, 2003-2024.** Highest: Commemorations 36.3%, Government Operations and Politics 9.9% (it probably includes naming federal buildings, not checked), Economics and Public Finance 7.7%. Lowest: Taxation 0.5% (63 of 11,682), Foreign Trade 0.7%, Labor 0.9%,
   Housing 1.0%, Education 1.1%.
4. **Time to law: partly as expected.** The median was 204 to 233 days in the 1970s, 132 to 215 from 1981 to 2016, and has been longer since 2017: 234, 300, 295 and 339 days.

## What is held

These are counts of our own rows. They were not compared with the publisher's lists in this audit, so nothing here is called complete. The database audit of 2026-12-28 lists 910 bill files of the 93rd, 94th and 106th Congress marked failed.

| Area | State on 2026-12-29 |
|---|---|
| Bills | Every Congress since the 93rd (1973), 382,777 in all. All have a title; all but 6, of the current Congress, have an introduction date |
| Sponsors | All but 42 bills; every federal sponsor and cosponsor is linked to a person by BioGuide |
| Topics | 379,646 of 382,777. Bills before 2003 mark it as `external_id LIKE 'policy-area:%'`, later ones as `metadata->>'kind' = 'policy_area'`. The new view reads both |
| Committees | 65 committee codes appear on bills. Three former committees have no entry in `core.committee`: House Children, Youth and Families; House Aging; Senate Year 2000 Technology Problem |
| Votes | House and Senate since 1989/1990, up to 2026-12-21. House: 21,334 of 22,581 votes (94.5%) lead to a bill; of the others most are quorum calls, motions to adjourn and approvals of the journal. Senate votes on nominations and treaties: all 3,453 lead to their record. They have no bill because they are not about one |
| Speeches, hearings | Congressional Record since 1994; hearing rosters linked by BioGuide |
| Lobbying | 282,788 links from a filing to a bill; 6,843 not linked because the text names another Congress |

Not measured: how many bills of each Congress have actions and subjects, compared with the publisher's own count. The counting query was stopped at its time limit.

## Gaps and needs

| # | Gap | Size | What to do |
|---|---|---|---|
| 1 | Laws of 1975-1982 not recorded | 2,076 bills (94th 308, 95th 803, 96th 736, 97th 229) | **Closed the same day** with `research-db link-bill-laws`, from files already kept. The new check `laws-recorded` finds none left and watches it |
| 2 | Laws whose bill's last action is something later | 51 bills of the 97th to 107th Congress, for example H.R. 1 of the 100th. Three more, signed 23 to 28 December 2026, have no law number yet | `link-bill-laws` looks only at the last action, so it cannot find them. It should look at action codes 36000 and 41000 |
| 3 | The report `mart_bill_overview` shows no summary for federal bills | 0 of 17,828 in the 117th, although `core.bill_summary` holds them | Read the summary table |
| 4 | Amendments of the 97th to 104th Congress, and their votes | Loading | Owned by the other session. From the 105th on they are loaded: 8,515 of 8,571 votes on amendments (99%) lead to their amendment |
| 5 | Summaries of the newest bills | 118th: 12,067 of 19,315; 119th: 6,711 of 21,059 | Not published yet. From bills of early 2023 to those of late 2024 the share falls from 100% to about 6%, in both chambers. Of 24 random `hr` and `s` bills of the 118th without a summary here, none has one in the publisher's current file; 5 of 5 with one here do. Why is not known |
| 6 | Past committee membership | Only today's members are held (529 people) | Needed for "who sat on the committee when the bill was there" and for report cards of a past date |
| 7 | Votes before 1989 by bill | Only from Voteview | No official machine-readable source is known to us |
| 8 | Bill text before 1989 | Laws only | Publisher limit as far as we know (`unverified`) |
| 9 | Dates that cannot be right | One bill text dated 2066, one House disclosure dated 3013 | Keep as published, and leave them out of timelines |
| 10 | Dates on which cosponsors signed, before 2003 | Not stored; only the name is | Look in the kept files first |
| 11 | The daily refresh failed on 2026-12-29 | Members and committees were refreshed; the run stopped at bills, so bill text, votes and nominations were not | It could not get the lock held by the amendment load. It will fail daily until that load ends |
| 12 | One wrong law in the publisher's file | H.R. 766 of the 119th carries Public Law 119-120, which S. 766 became | Keep as published. The new views do not use it |
| 13 | Report tables are rebuilt only by hand or by `research-db build` | All of them | Decide which to rebuild after the daily refresh |

## Datasets that would add most, in order

Official and free unless marked. None of these is loaded.

1. **Past committee membership**, for item 6. The source has to be found and checked first.
2. **Earmarks** (Community Project Funding, Congressionally Directed Spending): the clearest official link from a member to money for a place. Already in Linear as `CLO-300`.
3. **Rule-making**: reviews by the White House budget office (OIRA) and the comment dockets of Regulations.gov. With the Federal Register, now loading, they show what an agency did with a law.
4. **Disaster aid** (OpenFEMA) and **small-business loans** (SBA): money by county and year, beside the awards already held.
5. **Schools** (NCES, Civil Rights Data Collection) and **mortgages** (HMDA): outcomes by place.
6. **Precinct election results** (MIT Election Lab): needs the operator's yes, because it is not a government source.

## Next tasks for the research side

1. Repeat question 2 with only the cosponsors who signed before the committee acted.
2. One timeline for each bill: actions, votes, amendments, lobbying filings and spending in date order, both sides shown and no verdict.
3. Which organisations lobbied on bills that became law, by topic, using the 282,788 links.
4. The first member report card from the vision brief, for one House member, from the views that exist.

## How to use the new views

```sql
-- How health bills have fared, by Congress
SELECT congress, introduced, became_law, became_law_percent FROM mart.mart_policy_area_progress WHERE policy_area = 'Health' ORDER BY congress;
-- One member's own bills, by Congress
SELECT congress, introduced, left_committee, passed_a_chamber, became_law FROM mart.mart_member_bill_progress WHERE bioguide_id = 'P000197' ORDER BY congress;
```
