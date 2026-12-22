-- Timeline-only view of U.S. Senate LDA federal lobbying filings (Phase 7A / 8C).
-- Links each filing to canonical registrant and client organizations in
-- core.organization (resolved strictly by official LDA numeric IDs) with
-- income/expenses, issue codes, deterministic bill citation links, and primary-source links.
{{ config(materialized='view') }}

with bill_refs as (
    select
        document_id,
        count(*) as mentioned_bill_count,
        count(bill_id) as linked_bill_count,
        array_agg(raw_bill_citation order by bill_type, bill_number) as mentioned_bill_citations,
        array_remove(array_agg(bill_id order by bill_type, bill_number), null) as linked_bill_ids
    from {{ ref('mart_lobbying_bill_links') }}
    group by document_id
)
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
    coalesce(br.mentioned_bill_count, 0) as mentioned_bill_count,
    coalesce(br.linked_bill_count, 0) as linked_bill_count,
    br.mentioned_bill_citations,
    br.linked_bill_ids,
    d.canonical_url,
    d.artifact_id as source_artifact_id,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from {{ source('core', 'document') }} d
left join bill_refs br
  on br.document_id = d.document_id
where d.document_type = 'senate_lda_filing'
