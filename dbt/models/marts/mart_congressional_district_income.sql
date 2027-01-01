-- IRS Statistics of Income (SOI) congressional district tax data, one row per tax year x district (all returns).
-- Reads fact.irs_soi_district_value where row_kind = 'district' and agi_stub = 0 (all returns; income-class rows
-- remain in the fact table). All money amounts are in thousands of dollars; counts are returns or individuals.
-- district_geoid is state_fips || district_code, with DC's at-large code 00 mapped to 1198 so it matches
-- core.geography and the historical boundary files. district_boundary_vintage is the boundary year for the
-- file's Congress (2019 for the 116th, 2021 for the 117th, 2023 for the 118th); all 436 districts match a
-- boundary at that vintage. The district keys change at redistricting, so compare years by geography plus
-- boundary vintage, not by district_geoid alone. The publisher gives IRA distributions and pensions from tax year
-- 2019, and tax-exempt interest and rental and royalty income from 2022: those columns are NULL before, not zero. The 119th Congress (TIGER 2024) is not covered by this file.
{{ config(materialized='table') }}

with district_values as (
    select
        tax_year,
        congress,
        state_fips,
        district_code,
        variable,
        value
    from {{ source('fact', 'irs_soi_district_value') }}
    where row_kind = 'district'
      and agi_stub = 0
),
pivoted as (
    select
        tax_year,
        congress,
        state_fips,
        district_code,
        max(value) filter (where variable = 'N1') as returns,
        max(value) filter (where variable = 'N2') as individuals,
        max(value) filter (where variable = 'MARS1') as single_returns,
        max(value) filter (where variable = 'MARS2') as joint_returns,
        max(value) filter (where variable = 'MARS4') as head_of_household_returns,
        max(value) filter (where variable = 'A00100') as adjusted_gross_income_thousands,
        max(value) filter (where variable = 'A02650') as total_income_thousands,
        max(value) filter (where variable = 'A00200') as salaries_and_wages_thousands,
        max(value) filter (where variable = 'A00300') as taxable_interest_thousands,
        max(value) filter (where variable = 'A00400') as tax_exempt_interest_thousands,
        max(value) filter (where variable = 'A00600') as ordinary_dividends_thousands,
        max(value) filter (where variable = 'A00650') as qualified_dividends_thousands,
        max(value) filter (where variable = 'A00900') as business_profit_thousands,
        max(value) filter (where variable = 'A01000') as net_capital_gain_thousands,
        max(value) filter (where variable = 'A01400') as taxable_ira_distributions_thousands,
        max(value) filter (where variable = 'A01700') as taxable_pensions_and_annuities_thousands,
        max(value) filter (where variable = 'A02300') as unemployment_compensation_thousands,
        max(value) filter (where variable = 'A02500') as taxable_social_security_benefits_thousands,
        max(value) filter (where variable = 'A26270') as partnership_scorp_income_thousands,
        max(value) filter (where variable = 'A25870') as rental_royalty_income_thousands,
        max(value) filter (where variable = 'A02900') as statutory_adjustments_thousands,
        max(value) filter (where variable = 'A04450') as standard_deduction_thousands,
        max(value) filter (where variable = 'A04470') as itemized_deductions_thousands,
        max(value) filter (where variable = 'N04470') as itemized_deduction_returns,
        max(value) filter (where variable = 'A04800') as taxable_income_thousands,
        max(value) filter (where variable = 'A05800') as income_tax_before_credits_thousands,
        max(value) filter (where variable = 'A07100') as total_tax_credits_thousands,
        max(value) filter (where variable = 'A06500') as income_tax_after_credits_thousands,
        max(value) filter (where variable = 'A10300') as total_tax_liability_thousands,
        max(value) filter (where variable = 'A09600') as alternative_minimum_tax_thousands,
        max(value) filter (where variable = 'A10600') as total_tax_payments_thousands,
        max(value) filter (where variable = 'A09400') as self_employment_tax_thousands,
        max(value) filter (where variable = 'A59660') as earned_income_credit_thousands,
        max(value) filter (where variable = 'A11070') as refundable_child_tax_credit_thousands,
        max(value) filter (where variable = 'A85770') as total_premium_tax_credit_thousands,
        max(value) filter (where variable = 'A19700') as charitable_contributions_thousands,
        max(value) filter (where variable = 'A19300') as mortgage_interest_thousands
    from district_values
    group by 1, 2, 3, 4
)
select
    tax_year,
    congress,
    state_fips,
    district_code,
    case when state_fips = '11' and district_code = '00' then '1198' else state_fips || district_code end as district_geoid,
    case when congress = 119 then 2024 else 1789 + 2 * (congress - 1) end as district_boundary_vintage,
    tax_year || '|' || state_fips || '|' || district_code as district_year_key,
    returns,
    individuals,
    single_returns,
    joint_returns,
    head_of_household_returns,
    adjusted_gross_income_thousands,
    total_income_thousands,
    salaries_and_wages_thousands,
    taxable_interest_thousands,
    tax_exempt_interest_thousands,
    ordinary_dividends_thousands,
    qualified_dividends_thousands,
    business_profit_thousands,
    net_capital_gain_thousands,
    taxable_ira_distributions_thousands,
    taxable_pensions_and_annuities_thousands,
    unemployment_compensation_thousands,
    taxable_social_security_benefits_thousands,
    partnership_scorp_income_thousands,
    rental_royalty_income_thousands,
    statutory_adjustments_thousands,
    standard_deduction_thousands,
    itemized_deductions_thousands,
    itemized_deduction_returns,
    taxable_income_thousands,
    income_tax_before_credits_thousands,
    total_tax_credits_thousands,
    income_tax_after_credits_thousands,
    total_tax_liability_thousands,
    alternative_minimum_tax_thousands,
    total_tax_payments_thousands,
    self_employment_tax_thousands,
    earned_income_credit_thousands,
    refundable_child_tax_credit_thousands,
    total_premium_tax_credit_thousands,
    charitable_contributions_thousands,
    mortgage_interest_thousands,
    round((adjusted_gross_income_thousands * 1000.0 / nullif(returns, 0))::numeric, 2) as adjusted_gross_income_per_return_dollars,
    round((total_income_thousands * 1000.0 / nullif(returns, 0))::numeric, 2) as total_income_per_return_dollars,
    round((taxable_income_thousands * 1000.0 / nullif(returns, 0))::numeric, 2) as taxable_income_per_return_dollars,
    round((income_tax_after_credits_thousands * 1000.0 / nullif(returns, 0))::numeric, 2) as income_tax_after_credits_per_return_dollars,
    round((income_tax_after_credits_thousands / nullif(total_income_thousands, 0))::numeric, 4) as effective_income_tax_rate,
    round((itemized_deduction_returns / nullif(returns, 0))::numeric, 4) as itemized_deduction_return_share,
    'Not published, so NULL: IRA distributions and pensions in 2018, tax-exempt interest and rental and royalty income before 2022. Social Security, pensions and IRA distributions are the taxable part only. Amounts are in thousands of dollars unless the column ends in _dollars. agi_stub=0 is all returns; income classes stay in fact.irs_soi_district_value. district_geoid is state FIPS + district code, with DC code 00 mapped from 1100 to 1198 to match core.geography and the boundary files. Join core.geography_boundary at district_boundary_vintage (2019 for the 116th, 2021 for the 117th, 2023 for the 118th); all 436 districts match. District keys change at redistricting, so compare across years by geography plus boundary vintage. core.division_boundary holds only the 119th Congress, and this file ends with tax year 2023.'::text as caveat
from pivoted
