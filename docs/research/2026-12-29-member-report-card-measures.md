# Member report card: the measures (approved 2026-12-29)

**Status:** approved by the operator on 2026-12-29, before any member's results were read. A change to a definition needs a new version and a line here. It names no member and shows no member's results: the vision brief asks for definitions to be fixed before results are read.

It defines the numbers that `research-db member-report` should print, replaces nothing in the [vision brief](../../_bmad-output/planning-artifacts/briefs/brief-OpenDiscourse-2026-10-10/brief.md), and fills in the voting and
legislation rows of the [scorecard spec](2026-12-28-district-politician-scorecard-spec.md), section 3. The first card is for a U.S. House member; the same measures work for senators.

## Rules for every number

1. **One card is one member, one chamber, one Congress.** It has happened 12 times since the 101st Congress that a member voted in both chambers in one Congress; that makes two cards.
2. **Show the count behind each share**, such as "412 of 430 votes", with the date of the newest vote or bill used.
3. **Compare only with the median of the same chamber, party and Congress.** In the 118th House, 8.7% of Republican bills passed a chamber and 3.2% of Democratic ones; in the 117th, 5.0% and 9.0%. The party in control passes more, so a bare count misleads.
4. **No comparison on thin records.** Below the minimum in the table, print the count and "too few to compare". Members listed on fewer than half of the Congress's roll calls, because they joined late, left early or were Speaker, do not count toward the median. Neither do delegates, whom the profile now puts in the party groups.
5. **No total score, grade, rank or verdict word.** Say what happened, not what it means about the person.
6. **Every measure has a version.** Changing a definition makes a new version; old cards keep theirs.

## Measures of the first card

Reliability: *established* = counted from official records; *estimated* = comes from a model or needs a judgement.

| # | Measure | Exact definition | Minimum to compare | Source | Congresses | Reliability | What the reader must be told |
|---|---|---|---|---|---|---|---|
| 1 | Votes missed | Roll calls recorded "not voting", of all roll calls that list the member. "Present" is not missed. | 100 roll calls | `mart_member_voting_profile` | 101-119 | Established | The record gives no reason (illness, travel, campaign). The House lists its Speaker only on the votes the Speaker cast (137 of 998 in the 117th), so a Speaker shows few or none missed. From 15 May 2020 ([H.Res. 965](https://www.congress.gov/116/crec/2020/05/15/CREC-2020-05-15-pt1-PgH2019-2.pdf)) House members could vote by proxy, which may lower absences; the [rules of the 118th](https://sgp.fas.org/crs/misc/R47490.pdf), adopted on 9 January 2023, did not renew it. |
| 2 | Voted with own party when the parties split | Yes/no votes matching the majority of the member's party, of votes where most Democrats and most Republicans took opposite sides. | 50 such votes | same, `split_party_*` | 101-119 | Established | Not defined for independents (see below). |
| 3 | Bills introduced | Bills and joint resolutions the member sponsored. Simple and concurrent resolutions are left out: they cannot become law. | none | `mart_member_bill_progress` | 93-119 | Established | A count of activity, not of quality. A member with no bills has no row; count that as zero in the median. |
| 4 | Bills that moved | Of those: left committee, passed at least one chamber, became law. Three counts. | none | same | 93-119 | Established | Text enacted inside another member's bill is not credited. |
| 5 | Own bills with support from the other party | Of the member's bills, those with at least one cosponsor of the other party. | 5 bills | same, `with_other_party_cosponsor` | 93-119 | Established | One cosponsor is enough to count. In the 93rd Congress 68% of bills list no cosponsor, against 19% in the 118th, so do not compare across decades. Not defined for independents. |
| 6 | Support given to the other party's bills | Of the bills the member cosponsored, those sponsored by the other party. | 20 bills | new: `core.bill_sponsorship` with bill progress | 93-119 expected; checked for the 118th only | Established | Cosponsoring is not voting. Withdrawn cosponsors are not marked in our copy. Not defined for independents. |
| 7 | Position on the left-right scale | Voteview's DW-NOMINATE first dimension, with the party median beside it. | 20 votes in the Congress | `core.voteview_member` | 1-119 (205 rows unscored) | Estimated | A model of who votes with whom. It measures no policy. [One score covers a whole career](https://voteview.com/articles/data_help_members), so it cannot show a member moving; the same file has a score per Congress (Nokken-Poole) for that. |
| 8 | Where campaign money came from | Shares of money raised that came from people, PACs, party committees and the candidate. | a closed election cycle | `mart_member_campaign_finance` | cycles 1980-2026 | Established | Totals as reported to the FEC. The 2026 cycle is still being filed. Some members have two candidate numbers in a cycle; show both. |

Committees, latest votes, sponsored bills, PAC givers, lobbying and district figures stay in the report as lists, not measures.

Built as `mart.mart_member_report_card`. Two details the build settled: a member who served in both chambers is credited with each chamber's bills on that chamber's card, and measure 8 counts the candidate's own loans with the candidate's gifts. A member who changed party within a Congress is placed with the party of most of their votes.

**Correction, 2026-12-30 (definitions unchanged, still version 1).** The first build missed 72 cards and placed six members with the wrong party. Voteview gives a member who changes party a second number, and those rows were not linked to the
person. They are now found by the BioGuide ID printed on them. Medians moved by at most 0.03 in the shares, 0.01 on the left-right scale and 2 bills in the counts. The card now says when a member changed party in that Congress.

## What the data showed

Read from the live database on 2026-12-29, as totals only.

| Check | Result | Consequence |
|---|---|---|
| Party voting, all votes against split votes, 118th median | House 94.7% and 97.4%; Senate 95.2% and 98.5% | Use split votes. 22-30% of a typical member's votes do not split the parties and say little about loyalty. |
| Does party voting repeat from the 117th to the 118th? (1 = fully, 0 = not at all) | House 0.81, Senate 0.96 | A steady trait of a member. |
| Do missed votes repeat? | Member order between neighbouring Congresses since the 113th: 0.30 to 0.61 | Only partly. Show it as a fact about one Congress, never as a trait. |
| Do bill counts repeat from the 117th to the 118th? | Introduced 0.65, passed 0.55, law 0.58, other-party cosponsor share 0.71 | Fairly steady, but control of the chamber changes them, so rule 3 is needed. |
| Typical bills that became law, 118th | Median 0 in each party and chamber | Zero is normal. The median must be printed beside it. |
| Support given to the other party's bills, 118th, middle member (lowest and highest tenth) | House Democrats 20% (11-39), House Republicans 13% (4-28), Senate Democrats 16% (9-39), Senate Republicans 23% (14-40) | It separates members well. Whether it repeats between Congresses was not measured: the query was too slow. |
| Roll calls held against Voteview's list, 113th and 117th-119th | Senate equal in all four; House 2 to 6 more than Voteview | Small, not explained yet. |

## Found while drafting, and what was done

Items 1, 2, 3 and 5 are fixed in the views and the report (2026-12-29); each text below describes the state before. Items 4 and 6 are open. For item 3 the report keeps the older count, now labelled "bills and resolutions", and both views count laws the same way.

1. **Independents.** Three senators of the 118th are compared with each other as if independents were a party. Print "not applicable" until an official record of which party they sit with is loaded.
2. **Delegates.** The [delegates and Puerto Rico's resident commissioner](https://www.everycrsreport.com/reports/R48063.html) could vote in the Committee of the Whole, where amendments are decided, in the 103rd, 110th, 111th and 116th-118th Congresses, but never on passing a bill. Our rows match: amendment and similar votes only, none on passage, for those six Congresses and the 119th. Voteview lists them only for those Congresses, so the card reads their published terms for the others: 141 cards since 1973, none compared.
   Their rows carry the state code `XX` in most Congresses, and count in the party medians today. Give them the right state, leave them out of the medians, and print "cannot vote on passing bills".
3. **Two bill counts in one report.** Today's report prints `bills_sponsored` from `mart_member_legislative_profile`, which includes simple and concurrent resolutions; measure 3 leaves them out, so the two differ in 1,431 of 1,649 member-Congress rows of the 117th-119th.
   Counting resolutions back in, all rows of the 117th and 118th agree; 31 of the 119th differ by up to 5 bills, probably because the profile was built earlier. Laws differ in 4 rows: H.R. 766 of the 119th, and three bills signed in December 2026 that have no law number yet. Use measures 3 and 4 in both places.
4. **People not linked.** 3 of 453 Voteview House rows of the 119th have no person. Name the gap on the card.
5. **The party-voting line in today's report** uses all votes. Change it to measure 2.
6. **One very large count.** One member of the 118th sponsored 606 bills by our count. Settled: they are 606 different bill numbers, and our count for 2023 alone, 590 House bills, equals the figure the press [reported from the Library of Congress](https://news.yahoo.com/abnormal-number-andy-biggs-introduced-130127116.html).

## Not on the first card

| Item | Why not yet |
|---|---|
| Concentration of donors | The brief wants it. Totals exist, but donors have no official ID, so grouping them is an estimate that needs a measured error rate first. |
| Change in the district since first elected | The brief wants it. District lines moved, so two years can describe different places. Figures are held for eight maps, 2009 to 2024, but the table that converts one map to another covers only the 119th Congress's districts. It is context, never credit. |
| Stock trades | Keep the dated list and yearly counts the report already prints, with their warning. Reports are tied to a member by House seat and term, not by name: 57,226 trades are linked and 1,094 are not. Scanned forms and all Senate trades are missing, so it is no measure to compare members by. |
| Misconduct cases | 515 cases are held, from GovTrack, not a government source, and they include unproven allegations. The brief asks for a legal review before publishing about named people. |
| Changed positions, statements against votes | Needs a topic list and a hand-checked sample. |
| Effectiveness score | One number built from hidden weights. Measure 4 shows its parts instead. |

## Decisions of the operator, 2026-12-29

1. **The eight measures are approved** as defined above.
2. **Compare with the median, no rank.** A rank turns tiny differences into places; half of the House misses about 2% of votes or fewer.
3. **No misconduct cases on the first card**, until the legal review.
