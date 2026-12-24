# Campaign finance: candidates, committees, PAC money

What candidates for Congress and President raised and spent, and what committees gave them, per two-year cycle since 1980. Individual donors have [their own guide](fec.individual_contributions.md).

| Read | One row is |
|---|---|
| `mart.mart_member_campaign_finance` | a member's campaign in a cycle: receipts, spending, cash, where the money came from |
| `mart.mart_member_pac_transfers` | a committee and a member in a cycle: gifts, and spending for or against them |
| `mart.mart_member_fec_committees` | a committee that belongs to a member |

- **Load:** `research-db load-fec-summary --cycle 2026`, then `research-db load-fec-pas2 --cycle 2026`; `build-marts` rebuilds the summaries.
- **The rows as published** are in `stage.fec_row`, with every column in `raw`.
- **To a member:** the FEC candidate number stored with the person (`namespace = 'fec'`), never the name. Candidates who never served are only in the published rows.

## Traps
- **`contribution_amount` is a gift; `independent_support_amount` and `independent_oppose_amount` are not.** Others spent that money for or against the member, without them.
- **Memo rows** (`memo_transaction_count`) are listed for information and are usually part of another amount.
- **A member can have several candidate numbers**, one per office sought.
- **Totals run to `coverage_end_date_raw`**, so the current cycle is unfinished.
- **Money and votes side by side show timing, not cause.**

## Example
```sql
SELECT committee_name, sum(contribution_amount) AS given FROM mart.mart_member_pac_transfers
WHERE bioguide_id = 'P000197' AND cycle = 2024 GROUP BY 1 ORDER BY 2 DESC NULLS LAST LIMIT 10;
```

[Field list](../../inventory/fields/fec.campaign_finance.yaml), [charter](../../inventory/charters/fec.campaign_finance.yaml).
