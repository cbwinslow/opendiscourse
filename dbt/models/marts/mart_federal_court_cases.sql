-- Federal court cases with published opinions, from GovInfo. One row per case. last_opinion_date is the
-- date GovInfo gives the case. Names in case titles are not matched to people or organizations.
{{ config(materialized='view') }}

select
    d.document_id,
    d.source_key as package_id,
    d.title as case_name,
    d.published_at::date as last_opinion_date,
    d.metadata->>'court_code' as court_code,
    d.metadata->>'court_type' as court_type,
    d.metadata->>'court_state' as court_state,
    d.metadata->>'case_number' as case_number,
    d.metadata->>'case_kind' as case_kind,
    d.canonical_url,
    d.artifact_id as source_artifact_id,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from {{ source('core', 'document') }} d
where d.document_type = 'federal_court_case'
