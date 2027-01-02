# Dataset browser, citation links and operations page

Combines four Gemini pull requests (#509, #511, #513, #514) after review, with these faults fixed:

- The browser loaded at most 500 published datasets and counted only those. It now counts, filters and pages all of them
  in the database: 80,387 on 2027-01-02, the same as a direct count.
- Decimal amounts are sent as text, so long amounts keep every digit.
- A query over the time limit gives a plain message in the research tools instead of ending them.
- Congress numbers in law links read 101st, 102nd and 103rd. "410 U.S. 113" is no longer read as a Senate bill.
- The provider catalog says it is a selection, and that the licence is not recorded.
- The operations page counts every failing check, not only the 25 it lists, and masks keys in commands and errors.

Known limit: previews of `mart.mart_amendment_votes` and `mart.mart_county_year` pass the 15-second limit and say so.
