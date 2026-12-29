-- Join CBO baseline budget projections (fact.cbo_spending_account_key) to
-- USAspending federal awards (fact.federal_award_year) for a single fiscal year.
--
-- CBO publishes account identifiers as TINs (e.g., '017-0730-0-1-051'), where the
-- first two segments ('017-0730') match USAspending's Federal Account code in
-- `federal_accounts_funding_this_award` (which may list semicolon-separated codes).
-- Filtering by `fiscal_year` lets PostgreSQL prune to one yearly partition.
--
-- Parameters:
--   %(fiscal_year)s  integer  e.g. 2024
--   %(vintage)s      text     e.g. '2026-02'

WITH award_accounts AS (
    SELECT
        a.fiscal_year,
        btrim(code) AS federal_account_code,
        count(*) AS award_rows,
        sum(a.obligated_amount) AS total_obligated_usd
    FROM fact.federal_award_year a
    CROSS JOIN LATERAL unnest(string_to_array(a.federal_accounts_funding_this_award, ';')) AS code
    WHERE a.fiscal_year = %(fiscal_year)s
      AND a.federal_accounts_funding_this_award IS NOT NULL
      AND btrim(code) <> ''
    GROUP BY a.fiscal_year, btrim(code)
)
SELECT
    c.vintage,
    c.fiscal_year,
    c.federal_account_code,
    c.agency,
    c.bureau,
    c.title,
    c.function_code,
    c.subfunction_code,
    c.disc_or_mand,
    c.budget_authority_millions,
    c.outlays_millions,
    coalesce(w.award_rows, 0) AS usaspending_award_rows,
    coalesce(w.total_obligated_usd, 0) AS usaspending_obligated_usd
FROM fact.cbo_spending_account_key c
LEFT JOIN award_accounts w
  ON w.fiscal_year = c.fiscal_year
 AND w.federal_account_code = c.federal_account_code
WHERE c.vintage = %(vintage)s
  AND c.fiscal_year = %(fiscal_year)s
ORDER BY coalesce(w.total_obligated_usd, 0) DESC, c.outlays_millions DESC NULLS LAST;
