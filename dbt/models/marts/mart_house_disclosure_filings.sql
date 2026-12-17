-- Timeline-only view of U.S. House Clerk Financial Disclosure filings (Phase 5B).
-- Includes Periodic Transaction Reports (STOCK Act trades), Annual Disclosures,
-- Candidate Disclosures, and Amendments retained from official House Clerk XML indexes.
-- Carries explicit person_join_status='unlinked_no_bioguide_bridge' (zero name-matching)
-- and zero verdict labels.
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
    'unlinked_no_bioguide_bridge'::text as person_join_status,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from {{ source('core', 'document') }} d
where d.document_type = 'house_financial_disclosure'
