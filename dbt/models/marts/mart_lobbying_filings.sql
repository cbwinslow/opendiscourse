-- Timeline-only view of U.S. Senate LDA federal lobbying filings (Phase 7A).
-- Links each filing to canonical registrant and client organizations in
-- core.organization (resolved strictly by official LDA numeric IDs) with
-- income/expenses, issue codes, and primary-source PDF/API links.
{{ config(materialized='view') }}

select
    d.document_id,
    d.source_key as filing_uuid,
    (d.metadata->>'filing_year')::int as filing_year,
    d.metadata->>'filing_period' as filing_period,
    d.metadata->>'filing_type' as filing_type,
    d.published_at as posted_at,
    d.metadata->>'registrant_id' as lda_registrant_id,
    d.metadata->>'registrant_name' as registrant_name,
    nullif(d.metadata->>'registrant_organization_id', '')::uuid as registrant_organization_id,
    d.metadata->>'client_id' as lda_client_id,
    d.metadata->>'client_name' as client_name,
    nullif(d.metadata->>'client_organization_id', '')::uuid as client_organization_id,
    nullif(d.metadata->>'income', '')::numeric as lobbying_income,
    nullif(d.metadata->>'expenses', '')::numeric as lobbying_expenses,
    d.metadata->'issue_codes' as issue_codes,
    d.canonical_url,
    d.artifact_id as source_artifact_id,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from {{ source('core', 'document') }} d
where d.document_type = 'senate_lda_filing'
