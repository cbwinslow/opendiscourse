# What the House stock-trade filings show for the 119th Congress

Date: 2026-12-31. Data read from the live database on this day. Trades are dated from 3 January 2025
(the start of the 119th Congress) through 26 December 2026.

**This is a summary of public filings, not a comparison of members.** The approved report-card rule of
2026-12-29 already says stock trades are not a measure to compare members by: scanned paper forms and
all Senate trades are missing, and the number of lines a member files depends on whether a spouse, a
joint account or a managed account holds the assets. No member is ranked here.

## Answer

1. **128 of the 452 people who served in the House during the 119th Congress (28%)** had at least one
   readable, linked trade line dated in the period: 123 of the 437 whose terms run to 3 January 2027,
   and 11,000 transaction lines in all. That is 54 Democrats and 74 Republicans.
2. **Most lines are purchases and sales of stocks.** 5,288 purchases, 5,648 sales and 64 exchanges;
   9,605 of the 11,000 lines are coded "ST" (stocks). The owner column is blank on 5,827 lines; it names
   a spouse on 2,970, a joint account on 1,580 and a dependent child on 623.
3. **The forms give ranges, not amounts.** Adding the low end of every published range gives about
   **$348 million**; adding the high end gives about **$1.20 billion**. Another 13 lines are reported
   only as "Spouse/DC Over $1,000,000" and have no upper bound. Ranges overlap and are not profits or
   wealth.
4. **About one line in eight was filed more than 45 days after the trade.** 1,374 of 11,000 lines
   (12.5%) were filed more than 45 days later, 700 (6.4%) more than 90 days, and 43 more than a year
   (longest: 679 days). Counting members rather than lines, 17 of 54 Democrats (31%) and 24 of 74
   Republicans (32%) had at least one late line; the line-level shares differ more (6.2% of
   Democratic members' lines, 18.3% of Republican members' lines) because a few members with many
   lines filed many of them late.
5. **The most frequent stocks are large, widely held companies.** MSFT, NVDA, AAPL and AMZN top both
   the line count and the number of members who traded them.

| Ticker | Lines | Members | Low sum | High sum |
|---|---|---|---|---|
| MSFT | 166 | 34 | $15.3m | $47.8m |
| NVDA | 159 | 28 | $7.6m | $23.9m |
| AAPL | 112 | 37 | $13.1m | $58.0m |
| AMZN | 112 | 30 | $3.7m | $12.4m |
| META | 79 | 21 | $1.1m | $3.5m |
| AVGO | 79 | 21 | $1.5m | $7.1m |
| GOOGL | 76 | 27 | $4.1m | $15.3m |
| HD | 68 | 21 | $0.4m | $1.8m |

## How complete this is

House members file a Periodic Transaction Report for most transactions over $1,000, with a 45-day
deadline under the STOCK Act. We link a filed report to one member by House seat and term, never by
name. Among the 1,055 reports filed from 3 January 2025 through 31 December 2026:

| Link status | Reports |
|---|---|
| Linked to one member | 891 |
| Scanned paper form, not readable | 148 |
| Several members on the filing | 7 |
| Name conflict | 8 |
| Not a member's filing, readable | 1 |

- **Not included:** the 148 scanned paper forms (their trades are not in the counts above); the 15
  unlinked electronic reports where a member could not be fixed; and **all Senate trades**. The Senate
  table holds 2,447 reports and 16,912 trade lines, but the Senate filings in our records carry no
  official ID, so we do not link them to senators.
- **Printed count against lines read:** all 11,000 lines come from reports where the two agree
  (`read_status = 'read'`).
- **Duplicates:** 244 groups of lines repeat within the same report (same person, asset, date, type,
  owner and amount). 18 groups repeat across two documents and 1 group across four, likely amended
  filings. Lines are counted as filed; repeats were not removed.
- **Date typos:** 6 lines have a trade date later than the filing date (for example a trade dated
  26 December 2026 on a form filed 9 February 2026).
- **Line counts vary widely and do not mean more money:** across the 128 members, the median is 11
  lines and the largest is 1,735. A single transaction in a spouse's or managed account produces one
  line; a portfolio rebalance produces hundreds.

## What this cannot show

- Whether a trade was profitable, well timed, or connected to any legislation. Dates are as filed;
  holdings and prices are not in our tables.
- Whether a late filing was an oversight, a records problem or anything else. The courts and the House
  Ethics Committee can assess penalties; this note does not.
- All House trades or any Senate trades. Missing forms can hide trades in either direction.
- Anything about what a member knew when trading.

## Reliability

| Statement | Tier |
|---|---|
| Line counts, tickers, dates, owners and amount ranges from House electronic filings | established (as filed) |
| The link from a report to one member by House seat and term | established for the 891 linked reports |
| "Filed more than 45 days after the trade" computed from dates on the form | established; cause not investigated |
| The totals as full amounts or profits, or as a comparison of members | not supported |

## How to look up one member

`uv run research-db member-report <BIOGUIDE_ID>` prints that member's dated House trade list next to
their votes, bills, money and committees, with the same warnings. It selects by the date filed, not the date
traded, and prints 15 lines unless `--limit` asks for more, up to 500; for the rest, query
`mart.mart_member_trades` by `person_id`. The BioGuide ID for every current
member is in [member-report-cards-119th/data.csv](member-report-cards-119th/data.csv).

Queries used: `fact.house_trade` joined to `fact.house_trade_report` on `document_id`, filtered to
`link_status = 'linked'` and `traded_on` between 2025-01-03 and 2026-12-31; member names and party from
`mart.mart_member_report_card` (119th Congress, House).
