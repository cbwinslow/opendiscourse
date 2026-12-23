-- Timeline-only view of U.S. House Clerk Financial Disclosure filings (Phase 5B).
-- Includes Periodic Transaction Reports (STOCK Act trades), Annual Disclosures,
-- Candidate Disclosures, and Amendments retained from official House Clerk XML indexes.
-- Only trade reports carry a member, through the reviewed seat rule; everything else is unlinked.
{{ config(materialized='view') }}

select
    d.document_id,
    d.metadata->>'doc_id' as doc_id,
    (d.metadata->>'year')::int as filing_year,
    d.metadata->>'filing_type' as filing_type,
    d.metadata->>'filing_type_label' as filing_type_label,
    d.published_at::date as filing_date,
    d.metadata->>'state_dst' as state_district,
    d.metadata->>'filer_name_raw' as filer_name_raw,
    d.canonical_url,
    d.artifact_id as source_artifact_id,
    r.person_id,
    r.read_status as trade_read_status,
    coalesce(r.link_status, 'unlinked_no_bioguide_bridge') as person_join_status,
    'established'::text as reliability_tier,
    'v2'::text as metric_version
from {{ source('core', 'document') }} d
left join {{ source('fact', 'house_trade_report') }} r on r.document_id = d.document_id
where d.document_type = 'house_financial_disclosure'
