# The 119th Congress report card: medians and all 558 cards extracted

31 December 2026. No Linear issue (Linear not connected in this session). No schema change, nothing loaded.

- [The note](../research/2026-12-31-what-the-119th-congress-report-card-shows.md) describes the approved
  measures and gives the peer medians for the 119th Congress. The 558 cards cover 557 people (452 House
  cards including six delegates, 106 Senate cards); Kevin Hern has a card in both chambers.
- [data.csv](../research/member-report-cards-119th/data.csv) has one row per card and one column per
  measure; [medians.csv](../research/member-report-cards-119th/medians.csv) has the approved peer
  medians; [extract.py](../research/member-report-cards-119th/extract.py) regenerates both read-only.
- Medians: voted with own party 98.2% House D, 98.0% House R, 95.9% Senate D, 99.6% Senate R; votes
  missed 1.9%, 2.0%, 2.9%, 2.5%; bills became law 0, 0, 0, 1. Money figures cover the 2024 cycle and
  appear on 469 cards (434 House, 35 Senate); the other 89 cards have no 2024-cycle money row.
- Checked: every chamber-party group has one approved peer median in `mart_member_report_card` (52
  distinct groups in `medians.csv`); 6,898 rows for 7,254 possible figures (558 cards × 13 measures), of which
  6,879 hold a value; blanks mean no record or not applicable, not zero. `measures.csv` says which figures are
  too thin to compare.
- Not done: no measure definitions were changed; no ranks or scores; stock trades stay a list, per the
  approved rule.
