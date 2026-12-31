# What the 119th Congress report card shows about members

Date: 2026-12-31. Data read from the live database on this day. The measures were approved on
[2026-12-29](2026-12-29-member-report-card-measures.md), before any member's results were read.

## Answer

For the 119th Congress (2025-2026), the typical member of the House or Senate voted with their own party
on almost every vote that split the parties (96% to 99.6% in the middle of each party), missed about 2%
of recorded votes, and had no bill become law at the median (the middle Senate Republican had one).
Individuals were the largest source of campaign money listed here: 49% to 80% at the middle of each group,
depending on chamber and party, with PACs supplying most of the rest in the House and much less in the
Senate.

There is **no total score, grade or rank**. Each number is a fact about one Congress, defined once and
printed beside the median of the same chamber and party. The table below gives those approved medians so
a reader can see the typical member before looking up one person.

## The cards

- **558 cards for 557 people**: 452 House cards (including the six non-voting delegates) and 106 Senate
  cards. One person, Kevin Hern, has a House card and a Senate card because he moved from the House to
  the Senate within the 119th Congress.
- An **empty cell** in [data.csv](member-report-cards-119th/data.csv) means there is no figure: the measure does
  not apply (party measures for independents), there was nothing to count, or there is no 2024-cycle money
  report. Blank is not zero. A figure can be printed and still rest on too few votes or bills to compare;
  the `comparison` column of [measures.csv](member-report-cards-119th/measures.csv) says so.
- **Money figures cover the 2024 election cycle only** and appear on 469 cards (434 House, 35 Senate).
  The other 89 cards (18 House, 71 Senate) have no 2024-cycle money row.
- The medians leave out delegates, independents and members with too few records. Medians of votes and bills
  also leave out members listed on fewer than half of the roll calls; money medians do not. The counts behind each median are in
  [medians.csv](member-report-cards-119th/medians.csv).

## Medians in the 119th Congress, by chamber and party

| Measure (median of the group) | House D | House R | Senate D | Senate R |
|---|---|---|---|---|
| Votes missed (share of recorded votes) | 1.9% | 2.0% | 2.9% | 2.5% |
| Voted with own party when the parties split | 98.2% | 98.0% | 95.9% | 99.6% |
| Bills introduced (median) | 23 | 24 | 65 | 52 |
| Bills that left committee | 1 | 3 | 5 | 6 |
| Bills that passed a chamber | 1 | 2 | 2 | 3 |
| Bills that became law | 0 | 0 | 0 | 1 |
| Own bills with a cosponsor from the other party | 35.3% | 41.7% | 36.1% | 46.7% |
| Cosponsored bills from the other party | 20.1% | 10.9% | 21.9% | 18.9% |
| Left-right position (DW-NOMINATE, -1 to +1) | -0.39 | +0.53 | -0.36 | +0.54 |
| Campaign money from individuals | 58.3% | 48.8% | 79.8% | 50.5% |
| Campaign money from PACs | 36.8% | 36.2% | 5.5% | 15.8% |
| Campaign money from party committees | 0.0% | 0.0% | 0.0% | 0.01% |
| Campaign money from the candidate | 0.0% | 0.0% | 0.0% | 0.0% |

The Senate money medians rest on few people, 18 Democrats and 15 Republicans, because only a third of the
Senate is elected in one cycle.

The two Senate independents (who sit with the Democratic side but are not Democrats in our records)
have no party median; their cards are blank for party voting and cross-party cosponsoring, while their
left-right positions and money shares are printed without a comparison.

## How the 119th compares with the two Congresses before

The same approved medians, three Congresses in a row. These are context, not a change to blame on one
party; which party controlled each chamber changed across the period.

| Median | 117th | 118th | 119th |
|---|---|---|---|
| House D: voted with own party | 98.95% | 98.42% | 98.20% |
| House R: voted with own party | 96.55% | 95.58% | 98.01% |
| Senate D: voted with own party | 99.47% | 99.42% | 95.91% |
| Senate R: voted with own party | 93.28% | 95.17% | 99.55% |
| House D: votes missed | 0.70% | 2.66% | 1.88% |
| House R: votes missed | 1.90% | 2.13% | 2.01% |
| Senate D: votes missed | 1.58% | 1.66% | 2.90% |
| Senate R: votes missed | 4.48% | 5.21% | 2.50% |
| House D: money from individuals | 50.0% | 60.2% | 58.3% |
| House R: money from individuals | 51.0% | 55.5% | 48.8% |
| Senate D: money from individuals | 82.9% | 79.4% | 79.8% |
| Senate R: money from individuals | 65.0% | 60.6% | 50.5% |
| Senate D: bills became law | 2 | 0.5 | 0 |
| Senate R: bills became law | 1 | 0 | 1 |

The 119th Congress runs to 3 January 2027, so bill outcomes could still change in its last days.

## What each number means, and what it cannot show

- **Votes missed.** Roll calls where the member is recorded "not voting." The record gives no reason;
  absence is not misdoing. The Speaker is listed only on votes the Speaker casts, so a Speaker can show
  few or none. House proxy voting in 2020-2023 may lower absences; it was not renewed in 2023.
- **Voted with own party.** Only roll calls where most Democrats and most Republicans took opposite
  sides. It is not defined for independents. A member's share repeats strongly from one Congress to the
  next.
- **Bills introduced and moved.** Bills and joint resolutions only; simple and concurrent resolutions
  are left out because they cannot become law. A law is credited only to its sponsor. Counts depend on
  which party controls the chamber, so always compare with the member's own party median.
- **Support across parties.** One cosponsor from the other party is enough. Cosponsoring is not voting.
  Withdrawn cosponsors are not marked in our records.
- **Left-right position.** Voteview's DW-NOMINATE first dimension, a model of who votes with whom; it is
  **estimated**, not a record of positions, and one score covers a whole career.
- **Where the money came from.** Totals as reported to the FEC for the 2024 cycle; shares are of money
  raised. A member's own loans count as candidate money. PACs include other committees. These are
  reported totals, not audited; the 2026 cycle is still being filed and is not used here.
- **Bills that became law** counts bills whose official record of actions says they became law. A bill can
  count before its law number is published.

## Look up one member

Every card can be printed with the member's BioGuide ID (the ID in `bioguide_id` in
[data.csv](member-report-cards-119th/data.csv)):

```bash
uv run research-db member-report P000197
```

For Kevin Hern (H001082) this prints the House card only; the Senate card is a row in `data.csv`.

Add `--congress 119` for this Congress, `--json` for one object, or `--output card.md` for a file. The
same report adds committees, recent votes, sponsored bills, PAC donors, lobbying on the member's bills,
House stock-trade disclosures and district figures as lists, with their own warnings. Names are not
accepted as input.

## Reliability

| Statement | Tier |
|---|---|
| Vote shares, attendance, bill counts and status from official records | established |
| Campaign money shares from FEC reports, 2024 cycle | established |
| Left-right position from Voteview DW-NOMINATE | estimated (model) |
| A judgment about a member's character, competence or effect | not made |

## Files

- [extract.py](member-report-cards-119th/extract.py) — reads the database and writes the files below.
- [data.csv](member-report-cards-119th/data.csv) — 558 cards, one row each, one column per measure.
- [measures.csv](member-report-cards-119th/measures.csv) — the same figures, one per row, with the numerator, the
  denominator, whether the card compares it, and the FEC candidate ID. If a member ever has two IDs, both sets
  of money figures are here and the cell in `data.csv` is blank; no member has two in this Congress.
- [medians.csv](member-report-cards-119th/medians.csv) — approved peer medians with the member counts.
