-- Every federal award by fiscal year, recipient and place-of-performance district.
-- Grain: award x fiscal year (fact.federal_award_year). award_amount is that fiscal year's
-- money only, so an award's years can be added together. It is USAspending's own yearly measure: money obligated,
-- or for a loan what it costs the government (obligated_amount is about zero for loans; loan_face_value is the
-- sum lent, which is repaid and must not be added to award_amount). It is a view: the fact table is large and
-- indexed by recipient and district. The district is on the publisher's current map; an award without a
-- single district keeps a null district. Recipients link only by official UEI.
{{ config(materialized='view') }}

select
    a.award_key as generated_internal_id,
    a.fiscal_year,
    a.award_id,
    a.award_group,
    coalesce(a.generated_pragmatic_obligations, a.obligated_amount) as award_amount,
    a.obligated_amount,
    a.loan_face_value,
    a.recipient_name,
    a.recipient_uei,
    a.recipient_organization_id,
    ag.agency_name as awarding_agency,
    ag.sub_agency_name as awarding_sub_agency,
    a.first_action_date::text as start_date,
    a.last_action_date::text as end_date,
    a.description,
    a.program_code,
    a.product_code,
    g.geography_id as congressional_district_geography_id,
    a.place_district_geoid as congressional_district_geoid,
    a.place_state_fips as state_fips,
    a.place_state_fips as place_of_performance_state_code,
    a.place_county_geoid as place_of_performance_county_geoid,
    'https://www.usaspending.gov/award/' || a.award_key as canonical_url,
    a.source_artifact_id,
    'established'::text as reliability_tier,
    'v3'::text as metric_version
from {{ source('fact', 'federal_award_year') }} a
left join {{ source('fact', 'federal_award_agency') }} ag
  on ag.agency_code = a.agency_code and ag.sub_agency_code = a.sub_agency_code
left join {{ source('core', 'geography') }} g
  on g.geography_type = 'congressional_district' and g.geoid = a.place_district_geoid
