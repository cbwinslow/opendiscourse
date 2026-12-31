# What the House stock-trade filings show for the 119th Congress

31 December 2026. No Linear issue (Linear not connected in this session). No schema change, nothing loaded.

- [The note](../research/2026-12-31-house-stock-trades-119th.md) summarises the readable, linked House
  Periodic Transaction Reports for trades dated 3 January 2025 to 26 December 2026, from
  `fact.house_trade` joined to `fact.house_trade_report` on `document_id`.
- 128 of 452 people who served in the House (54 Democrats, 74 Republicans) had at least one linked line;
  11,000 lines: 5,288 purchases, 5,648 sales, 64 exchanges. Published range bounds sum to $348 million
  (low) and $1.20 billion (high); 13 lines have no upper bound.
- 1,374 lines (12.5%) were filed more than 45 days after the trade; 700 (6.4%) more than 90 days;
  43 more than a year (longest 679 days). By members, 17 of 54 Democrats and 24 of 74 Republicans had
  at least one late line.
- Coverage: among 1,055 House reports filed since 3 January 2025, 891 are linked, 148 are scanned paper
  forms, 15 could not be linked to one member and 1 is not a member's filing. Senate trades are not linked (no
  official ID in `fact.senate_trade_report`). Per the approved report-card rule, trades are not a
  measure to compare members by and no member is ranked.
- Checked: duplicate lines (245 groups within a report, 19 across documents), 6 lines with a trade date
  after the filing date, 13 lines with no upper bound.
- Not done: Senate trades; scanned paper forms; linking trades to holdings or prices.
