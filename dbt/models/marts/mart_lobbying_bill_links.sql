-- Deterministic bill-citation links extracted from U.S. Senate LDA lobbying filings (Phase 8C).
-- Extracts explicit Congressional bill numbers (H.R., S., H.J.Res., S.J.Res., H.Con.Res.,
-- S.Con.Res., H.Res., S.Res.) printed in lobbying_activities[].description and joins them
-- to core.bill strictly by (congress, bill_type, bill_number). congress_basis says where the
-- Congress came from:
--   stated_with_citation  the filer wrote it next to the bill number, e.g. H.R. 5376 (117th Congress)
--   filing_year           nothing contradicts the filing year (((filing_year - 1789) / 2) + 1)
--   ambiguous             the text names a different Congress elsewhere; kept but never linked
-- "U.S. 232" is not Senate bill 232. Unmatched citations are retained with bill_id IS NULL and an
-- explicit bill_link_status. reliability_tier = 'estimated': citations come from filer free text.
{{ config(materialized='table', indexes=[{'columns': ['bill_id']}, {'columns': ['document_id']}]) }}

with activity_texts as (
    select
        d.document_id,
        d.source_key as filing_uuid,
        (d.metadata->>'filing_year')::int as filing_year,
        (((d.metadata->>'filing_year')::int - 1789) / 2) + 1 as filing_congress,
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
-- materialized: otherwise PostgreSQL reads all 12 million documents one by one in the order of their IDs to save the sort below
extracted as materialized (
    select
        a.document_id,
        a.filing_uuid,
        a.filing_year,
        a.filing_congress,
        m[3]::int as stated_congress,
        exists (
            select 1
            from regexp_matches(
                a.activity_description, '\m(\d{2,3})(?:st|nd|rd|th)\s+Cong(?:ress)?\M', 'gi'
            ) as named
            where named[1]::int <> a.filing_congress
        ) as names_other_congress,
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
        '(?<!\mU\.\s*)\m(H\.?\s*J\.?\s*Res\.?|S\.?\s*J\.?\s*Res\.?|H\.?\s*Con\.?\s*Res\.?|S\.?\s*Con\.?\s*Res\.?|H\.?\s*Res\.?|S\.?\s*Res\.?|H\.?\s*R\.?|S\.)\s*(\d{1,5})\M'
        '(?:[\s,]*\(?\s*(\d{2,3})(?:st|nd|rd|th)\s+Cong(?:ress)?\M)?',
        'gi'
    ) as m
),
resolved as (
    select
        *,
        case
            when stated_congress is not null then stated_congress
            when not names_other_congress then filing_congress
        end as inferred_congress,
        case
            when stated_congress is not null then 'stated_with_citation'
            when not names_other_congress then 'filing_year'
            else 'ambiguous'
        end as congress_basis
    from extracted
    where bill_type is not null
),
dedup as (
    select distinct on (document_id, inferred_congress, bill_type, bill_number)
        document_id,
        filing_uuid,
        filing_year,
        inferred_congress,
        congress_basis,
        registrant_organization_id,
        client_organization_id,
        issue_code,
        raw_bill_citation,
        bill_type,
        bill_number,
        canonical_url,
        source_artifact_id
    from resolved
    order by document_id, inferred_congress, bill_type, bill_number, issue_code
)
select
    d.document_id,
    d.filing_uuid,
    d.filing_year,
    d.inferred_congress,
    d.congress_basis,
    d.registrant_organization_id,
    d.client_organization_id,
    d.issue_code,
    d.raw_bill_citation,
    d.bill_type,
    d.bill_number,
    b.bill_id,
    case
        when b.bill_id is not null then 'matched_by_identifier'
        when d.congress_basis = 'ambiguous' then 'ambiguous_congress'
        else 'bill_not_in_warehouse'
    end as bill_link_status,
    d.canonical_url,
    d.source_artifact_id,
    'estimated'::text as reliability_tier,
    'v2'::text as metric_version
from dedup d
left join {{ source('core', 'bill') }} b
  on b.jurisdiction = 'us'
 and b.legislative_session = d.inferred_congress::text
 and b.bill_type = d.bill_type
 and b.bill_number = d.bill_number::text
