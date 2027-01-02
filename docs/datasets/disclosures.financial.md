# House financial disclosures and stock trades

The list of every financial report by House members and candidates since 2008, and each trade in the reports the STOCK Act requires, since 2013.

| Table | One row is |
|---|---|
| `core.document`, `document_type = 'house_financial_disclosure'` | a report in the Clerk's yearly list |
| `fact.house_trade_report` | a trade report: when it was filed, for which seat, whether it could be read |
| `fact.house_trade` | one trade in it: who, what, when, bought or sold, and the range of its value |

- **Load:** `research-db load-house-fd --year 2026`, then `research-db load-house-trades --year 2026`.
- **To a member:** through the House seat printed on the report and the dates of terms, never by name alone. Use rows with `link_status = 'linked'`; the others say why not.

## Rules
**5 U.S.C. 13107 forbids** using these reports for commercial purposes (other than news media informing the public), for credit ratings, or to raise money.

## Traps
- **Amounts are ranges.** `$1,001 - $15,000` can be either end. Never add them up as if exact; `amount_low` and `amount_high` give the bounds.
- **The owner may be someone else:** `owner_code` `SP` is the spouse, `JT` joint, `DC` a dependent child; empty means the member.
- **A trade is not proof of anything.** Many are made by advisers or funds. Show the dates; do not judge.
- **Filers mistype dates.** Some trades are dated after their report (64 are listed in `inventory/corrections/known_errors.yaml`; check `trades-after-filing` fails on any other).

## Known gaps
- Reports filed on paper are pictures without text. They are listed with `read_status` but their trades are not read.
- Senators' reports are on another website and are not loaded.

## Example
```sql
SELECT p.full_name, t.traded_on, r.filed_on, t.transaction_type, t.ticker, t.amount_text
FROM fact.house_trade t JOIN fact.house_trade_report r USING (document_id) JOIN core.person p USING (person_id)
WHERE t.ticker = 'NVDA' AND r.link_status = 'linked' ORDER BY t.traded_on DESC LIMIT 5;
```

[Field list](../../inventory/fields/disclosures.financial.yaml), [charter](../../inventory/charters/disclosures.financial.yaml).
