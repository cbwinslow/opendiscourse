-- Federal contracts by fiscal year with their terms in words: how they were competed, priced and set aside.
-- Grain: contract x fiscal year. obligated_amount is that year's money and adds up across years; the
-- total and potential values describe the whole contract and must not be added across its years.
-- number_of_offers_received is what the agency reported; one offer is a fact about the bidding, not a finding.
{{ config(materialized='view') }}

select
    a.fiscal_year,
    a.award_key,
    a.award_id,
    a.parent_award_id_piid as parent_award_id,
    a.recipient_organization_id,
    a.recipient_uei,
    a.recipient_name,
    ag.agency_name as awarding_agency,
    ag.sub_agency_name as awarding_sub_agency,
    fund.agency_name as funding_agency,
    a.obligated_amount,
    a.current_total_value_of_award,
    a.potential_total_value_of_award,
    a.period_of_performance_start_date,
    a.period_of_performance_current_end_date,
    a.period_of_performance_potential_end_date,
    a.number_of_offers_received,
    comp.label as extent_competed,
    sole.label as reason_not_competed,
    setaside.label as set_aside,
    price.label as contract_pricing,
    size.label as business_size,
    naics.label as industry,
    psc.label as product_or_service,
    a.place_district_geoid,
    a.prime_award_transaction_place_of_performance_cd_original as place_district_as_published_then,
    a.description,
    'https://www.usaspending.gov/award/' || a.award_key as canonical_url,
    a.source_artifact_id,
    'established'::text as reliability_tier
from {{ source('fact', 'federal_award_year') }} a
left join {{ source('fact', 'federal_award_agency') }} ag on ag.agency_code = a.agency_code and ag.sub_agency_code = a.sub_agency_code
left join {{ source('fact', 'federal_award_agency') }} fund
  on fund.agency_code = a.funding_agency_code and fund.sub_agency_code = a.funding_sub_agency_code
{% for alias, field, col in [
    ('comp', 'competition_code', 'competition_code'),
    ('sole', 'other_than_full_and_open_competition_code', 'other_than_full_and_open_competition_code'),
    ('setaside', 'type_of_set_aside_code', 'type_of_set_aside_code'),
    ('price', 'type_of_contract_pricing_code', 'type_of_contract_pricing_code'),
    ('size', 'contracting_officers_determination_of_business_size_code', 'contracting_officers_determination_of_business_size_code'),
    ('naics', 'program_code', 'program_code'),
    ('psc', 'product_code', 'product_code'),
] -%}
left join {{ source('fact', 'federal_award_code') }} {{ alias }}
  on {{ alias }}.family = 'contracts' and {{ alias }}.field = '{{ field }}' and {{ alias }}.code = a.{{ col }}
{% endfor -%}
where a.award_group in ('contracts', 'contract_vehicles')
