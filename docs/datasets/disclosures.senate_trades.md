# Senate stock trades (STOCK Act PTRs)

Source: [U.S. Senate Electronic Financial Disclosure (eFD)](https://efdsearch.senate.gov/search/) Periodic Transaction Reports (`report_types=[11]`, 2012–present). Pure-HTTP session and pagination adapted from the MIT-licensed [`DMulajkar/Quantgress`](https://github.com/DMulajkar/Quantgress) (`scrape_senate.py`).

## What a row is

- **`fact.senate_trade_report`**: one Senate periodic transaction report (`electronic` HTML table or `paper` scan), retaining the raw HTML artifact checksum and full listing metadata in `raw_record`.
- **`fact.senate_trade`**: one disclosed transaction row from an electronic PTR table, preserving every published column including `#`, `Comment`, and `raw_record` (`jsonb`). Amounts are stored as published ranges (`amount_low`, `amount_high`), never midpoints.

## How to load and resume

```bash
uv run research-db load-senate-trades --year 2026
uv run research-db load-senate-trades --year 2026 --limit 10
```

Interruptions are safe: reports already stored with status `read`, `empty`, or `paper` are skipped on rerun.

## Person linking & known traps

- Unlike the House seat index, `efdsearch.senate.gov` does not publish BioGuide or LIS IDs on PTR listings or pages. Under OpenDiscourse's no-name-matching rule, `person_id` remains `NULL` (`link_status = 'no_official_id'`) until a reviewed non-name-matching rule is approved.
- Older paper-only filings (`/search/view/paper/...`) have no HTML table and are recorded with `read_status = 'paper'`.
- Open-ended top brackets (such as `Over $50,000,000` or `$50,000,001 -`) keep `amount_high IS NULL`.

## Example query

```sql
SELECT r.filed_on, r.office, t.ticker, t.asset_name, t.transaction_type, t.amount_text, t.comment
FROM fact.senate_trade t
JOIN fact.senate_trade_report r USING (report_id)
WHERE t.ticker IS NOT NULL
ORDER BY r.filed_on DESC, t.line_number
LIMIT 20;
```
