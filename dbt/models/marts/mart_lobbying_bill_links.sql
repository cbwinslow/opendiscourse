-- Deterministic bill-citation links extracted from U.S. Senate LDA lobbying filings (Phase 8C).
-- Extracts explicit Congressional bill numbers (H.R., S., H.J.Res., S.J.Res., H.Con.Res.,
-- S.Con.Res., H.Res., S.Res.) printed in lobbying_activities[].description and joins them
-- to core.bill strictly by (congress, bill_type, bill_number), where congress is derived
-- from filing_year (((filing_year - 1789) / 2) + 1).
-- Never guesses ambiguous text; unmatched citations are retained with bill_id IS NULL and
-- bill_link_status = 'bill_not_in_warehouse'. Marked reliability_tier = 'estimated' because
-- the Congress is inferred from filing_year and citations originate in filer free text.
{{ config(materialized='view') }}

with activity_texts as (
    select
        d.document_id,
        d.source_key as filing_uuid,
        (d.metadata->>'filing_year')::int as filing_year,
        (((d.metadata->>'filing_year')::int - 1789) / 2) + 1 as inferred_congress,
        nullif(d.metadata->>'registrant_organization_id', '')::uuid as registrant_organization_id,
        nullif(d.metadata->>'client_organization_id', '')::uuid as client_organization_id,
        act->>'general_issue_code' as issue_code,
        act->>'description' as activity_description,
        d.canonical_url,
        d.artifact_id as source_artifact_id
    from {{ source('core', 'document') }} d
    cross join lateral jsonb_array_elements(
        coalesce(d.metadata->'raw'->'lobbying_activities', '[]'::jsonb)
    ) as act
    where d.document_type = 'senate_lda_filing'
      and nullif(d.metadata->>'filing_year', '') is not null
      and nullif(act->>'description', '') is not null
),
extracted as (
    select
        a.document_id,
        a.filing_uuid,
        a.filing_year,
        a.inferred_congress,
        a.registrant_organization_id,
        a.client_organization_id,
        a.issue_code,
        trim(m[1]) || ' ' || m[2] as raw_bill_citation,
        case
            when lower(regexp_replace(m[1], '[^a-zA-Z]', '', 'g')) = 'hr' then 'hr'
            when lower(regexp_replace(m[1], '[^a-zA-Z]', '', 'g')) = 's' then 's'
            when lower(regexp_replace(m[1], '[^a-zA-Z]', '', 'g')) = 'hjres' then 'hjres'
            when lower(regexp_replace(m[1], '[^a-zA-Z]', '', 'g')) = 'sjres' then 'sjres'
            when lower(regexp_replace(m[1], '[^a-zA-Z]', '', 'g')) = 'hconres' then 'hconres'
            when lower(regexp_replace(m[1], '[^a-zA-Z]', '', 'g')) = 'sconres' then 'sconres'
            when lower(regexp_replace(m[1], '[^a-zA-Z]', '', 'g')) = 'hres' then 'hres'
            when lower(regexp_replace(m[1], '[^a-zA-Z]', '', 'g')) = 'sres' then 'sres'
        end as bill_type,
        m[2]::int as bill_number,
        a.canonical_url,
        a.source_artifact_id
    from activity_texts a
    cross join lateral regexp_matches(
        a.activity_description,
        '\m(H\.?\s*J\.?\s*Res\.?|S\.?\s*J\.?\s*Res\.?|H\.?\s*Con\.?\s*Res\.?|S\.?\s*Con\.?\s*Res\.?|H\.?\s*Res\.?|S\.?\s*Res\.?|H\.?\s*R\.?|S\.)\s*(\d{1,5})\M',
        'gi'
    ) as m
),
dedup as (
    select distinct on (document_id, inferred_congress, bill_type, bill_number)
        document_id,
        filing_uuid,
        filing_year,
        inferred_congress,
        registrant_organization_id,
        client_organization_id,
        issue_code,
        raw_bill_citation,
        bill_type,
        bill_number,
        canonical_url,
        source_artifact_id
    from extracted
    where bill_type is not null
    order by document_id, inferred_congress, bill_type, bill_number, issue_code
)
select
    d.document_id,
    d.filing_uuid,
    d.filing_year,
    d.inferred_congress,
    d.registrant_organization_id,
    d.client_organization_id,
    d.issue_code,
    d.raw_bill_citation,
    d.bill_type,
    d.bill_number,
    b.bill_id,
    case
        when b.bill_id is not null then 'matched_by_identifier'
        else 'bill_not_in_warehouse'
    end as bill_link_status,
    d.canonical_url,
    d.source_artifact_id,
    'estimated'::text as reliability_tier,
    'v1'::text as metric_version
from dedup d
left join {{ source('core', 'bill') }} b
  on b.jurisdiction = 'us'
 and b.legislative_session = d.inferred_congress::text
 and b.bill_type = d.bill_type
 and b.bill_number = d.bill_number::text
