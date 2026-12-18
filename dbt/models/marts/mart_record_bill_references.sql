-- One row per bill reference printed in a Congressional Record granule (Phase 8C), linked
-- to core.bill only by exact congress + bill type + number (federal, jurisdiction 'us').
-- Unmatched references are kept with a null bill_id rather than dropped.
{{ config(materialized='view') }}

select
    d.document_id,
    d.source_key as granule_id,
    d.metadata->>'issue' as issue_id,
    d.title,
    d.published_at,
    r->>'congress' as congress,
    lower(r->>'type') as bill_type,
    r->>'number' as bill_number,
    r->>'context' as reference_context,
    b.bill_id,
    case when b.bill_id is null then 'bill_not_in_warehouse' else 'matched_by_identifier' end
        as bill_link_status,
    d.canonical_url,
    d.artifact_id as source_artifact_id,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from {{ source('core', 'document') }} d
cross join lateral jsonb_array_elements(coalesce(d.metadata->'bill_references', '[]'::jsonb)) as r
left join {{ source('core', 'bill') }} b
  on b.jurisdiction = 'us'
 and b.legislative_session = r->>'congress'
 and b.bill_type = lower(r->>'type')
 and b.bill_number = r->>'number'
where d.document_type = 'govinfo_crec_granule'
