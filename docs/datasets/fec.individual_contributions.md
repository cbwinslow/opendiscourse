# Itemized contributions by individuals (FEC)

Every contribution by an individual that the FEC lists in its bulk files, 1980 to the current cycle: who gave, where they live, employer, occupation, date, amount and
the committee that received it. Read the view `fact.fec_individual_contribution`; one row is one line of the FEC's file.

- **Load or refresh:** `research-db load-fec-indiv --cycle 2026`. It fetches the file only when the FEC has published a newer one. A rerun continues an interrupted load.
- **Recipient:** `cmte_id` is the committee's FEC number. Members of Congress reach their committees through `mart.mart_member_fec_committees`.
- **Ledger:** `fact.fec_individual_file` has one row per cycle in use, with its row count and total.

## Rules
- **52 U.S.C. 30111(a)(4):** names and addresses may not be sold or used to solicit contributions or for commercial purposes. Show this notice with the data.
- **Equal names are not one person.** Contributors have no official identifier. Never link them to `core.person`.

## Traps
- **It is a subset.** The FEC includes a contribution when it is over $200 for the cycle or year (2015 on), $200 or more in the period (1989-2014), or $500 or more (1975-1988).
  Small gifts are only in the committee totals. For 2012 the file holds $4.03 billion, while committees reported $4.37 billion itemized and $6.23 billion in all. Years with
  different limits do not compare directly.
- **Memo rows** (`memo_cd = 'X'`) are not part of the committee's reported total, often because the money is also listed elsewhere. The FEC says to include them in analysis of
  this file. Decide per question, and say which you did.
- **Not every row is money coming in.** `transaction_tp` `22Y`, `20Y` and `21Y` are refunds, and `24I` and `24T` are earmarked gifts passed on. Filter by type before adding up.
- **Dates can be wrong.** The FEC prints what was filed, so years far outside the cycle occur. An unreadable date is NULL, with its text in `transaction_date_text`.
- The archives also hold `by_date/` files. They repeat `itcont.txt` and are not loaded.

## Publisher's documentation
<https://www.fec.gov/campaign-finance-data/contributions-individuals-file-description/>
