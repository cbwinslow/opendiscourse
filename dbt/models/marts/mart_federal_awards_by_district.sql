-- Federal awards by Congressional district (Phase 7C).
-- One row per USAspending federal contract or grant award loaded into
-- core.document (document_type='usaspending_award'), joined directly to
-- core.geography Congressional districts by the place-of-performance district
-- geoid. Awards whose source carries no district remain as rows with a null
-- district so nothing is silently dropped.
{{ config(materialized='table') }}

with awards as (
    select
        d.document_id,
        d.source_key as generated_internal_id,
        d.metadata->>'award_id' as award_id,
        d.metadata->>'award_group' as award_group,
        nullif(d.metadata->>'award_amount', '')::numeric as award_amount,
        d.metadata->>'recipient_name' as recipient_name,
        d.metadata->>'recipient_uei' as recipient_uei,
        nullif(d.metadata->>'recipient_organization_id', '')::uuid as recipient_organization_id,
        d.metadata->>'awarding_agency' as awarding_agency,
        d.metadata->>'awarding_sub_agency' as awarding_sub_agency,
        d.metadata->>'start_date' as start_date,
        d.metadata->>'end_date' as end_date,
        d.metadata->>'description' as description,
        d.metadata->>'place_of_performance_state_code' as place_of_performance_state_code,
        d.metadata->>'place_of_performance_city_code' as place_of_performance_city_code,
        d.metadata->>'place_of_performance_zip5' as place_of_performance_zip5,
        d.metadata->>'place_of_performance_congressional_code' as congressional_code,
        d.metadata->>'congressional_district_geoid' as congressional_district_geoid,
        d.canonical_url,
        d.artifact_id as source_artifact_id
    from {{ source('core', 'document') }} d
    where d.document_type = 'usaspending_award'
)
select
    a.document_id,
    a.generated_internal_id,
    a.award_id,
    a.award_group,
    a.award_amount,
    a.recipient_name,
    a.recipient_uei,
    a.recipient_organization_id,
    a.awarding_agency,
    a.awarding_sub_agency,
    a.start_date,
    a.end_date,
    a.description,
    g.geography_id as congressional_district_geography_id,
    a.congressional_district_geoid,
    g.state_fips,
    a.place_of_performance_state_code,
    a.place_of_performance_city_code,
    a.place_of_performance_zip5,
    a.congressional_code,
    a.canonical_url,
    a.source_artifact_id,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from awards a
left join {{ source('core', 'geography') }} g
  on g.geography_type = 'congressional_district'
 and g.geoid = a.congressional_district_geoid
