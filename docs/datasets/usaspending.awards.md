# Federal awards (USAspending)

Every contract, grant, loan and payment the federal government reported since fiscal year 2007.

| Table | One row is |
|---|---|
| `fact.federal_award_year` | an award in a fiscal year, with about 160 published columns |
| `fact.federal_award_recipient_year` | a recipient in a fiscal year: address, parent, kind of business, officers' pay |
| `fact.federal_award_agency`, `fact.federal_award_code` | names of agencies and codes |
| `fact.award_district_total` | the publisher's own total for a congressional district, year and kind of award, since 2008 |

- **Load:** `research-db load-federal-awards --fiscal-year 2026`, `research-db load-award-districts --fiscal-year 2026 --both-scopes`.
- **Recipient:** `recipient_uei` is the government's number for a company; `recipient_organization_id` points to `core.organization`.
- **Place:** county and district codes for both the recipient (`recipient_*`) and where the work is done (`place_*`).
- **Check:** `awards-match-publisher` compares 2008-2025 with USAspending's own yearly totals, within 1 percent. Its search has no 2007.

## Traps
- **Amounts are promises, not payments.** `obligated_amount` is what the government committed; a negative amount reduces an earlier award.
- **Loans:** `loan_face_value` is the amount lent. The cost to the government is `total_loan_subsidy_cost`. Do not add face value to grants.
- **A fiscal year starts on October 1** of the year before.
- **An award appears once per year in which it changed.** Add up years for its life; do not count rows as awards across years.
- **District codes follow the publisher's current map**, also for old awards.
- **Unnamed recipients:** `MULTIPLE RECIPIENTS` stands for payments to many people, `MISCELLANEOUS FOREIGN AWARDEES` for many firms. Leave them out of rankings.
- **Always filter `fiscal_year`.** The table is cut up by year; without it a query reads some 180 million rows.

## Example
```sql
SELECT a.agency_name, round(sum(w.obligated_amount) / 1e9, 2) AS billions   -- reads a whole year: takes minutes
FROM fact.federal_award_year w JOIN fact.federal_award_agency a USING (agency_code, sub_agency_code)
WHERE w.fiscal_year = 2024 AND w.award_group LIKE 'contract%' GROUP BY 1 ORDER BY 2 DESC LIMIT 5;
```

Field lists: [awards](../../inventory/fields/usaspending.awards.yaml), [district totals](../../inventory/fields/usaspending.award_districts.yaml).
