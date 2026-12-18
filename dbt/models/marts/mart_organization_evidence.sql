-- Unified per-organization evidence timeline (Phase 8A). One row per evidence
-- item keyed by core.organization.organization_id, resolved only through official
-- identifiers (EIN, UEI, Senate LDA registrant/client IDs). Domains:
-- lobbying_registrant, lobbying_client, nonprofit_filing, federal_award.
-- Never name-matched; rows whose organization could not be resolved are omitted
-- here and remain visible in their own domain marts.
{{ config(materialized='view') }}

select
    l.registrant_organization_id as organization_id,
    'lobbying_registrant'::text as domain,
    l.filing_uuid as source_record_id,
    l.posted_at as occurred_at,
    l.filing_period || ' ' || l.filing_year::text || ' lobbying filing for ' || l.client_name as title,
    'registrant'::text as role,
    l.lobbying_income as amount,
    l.canonical_url,
    l.source_artifact_id,
    l.reliability_tier,
    l.metric_version
from {{ ref('mart_lobbying_filings') }} l
where l.registrant_organization_id is not null

union all

select
    l.client_organization_id,
    'lobbying_client'::text,
    l.filing_uuid,
    l.posted_at,
    l.filing_period || ' ' || l.filing_year::text || ' lobbying filing by ' || l.registrant_name,
    'client'::text,
    l.lobbying_expenses,
    l.canonical_url,
    l.source_artifact_id,
    l.reliability_tier,
    l.metric_version
from {{ ref('mart_lobbying_filings') }} l
where l.client_organization_id is not null

union all

select
    nullif(d.metadata->>'organization_id', '')::uuid,
    'nonprofit_filing'::text,
    d.source_key,
    d.published_at,
    'IRS Form ' || coalesce(d.metadata->>'return_type', '990') || ' tax period ' || coalesce(d.metadata->>'tax_period', 'unknown'),
    'filer'::text,
    null::numeric,
    d.canonical_url,
    d.artifact_id,
    'established'::text,
    'v1'::text
from {{ source('core', 'document') }} d
where d.document_type = 'irs_form_990'
  and nullif(d.metadata->>'organization_id', '') is not null

union all

select
    a.recipient_organization_id,
    'federal_award'::text,
    a.generated_internal_id,
    nullif(a.start_date, '')::timestamptz,
    coalesce(a.description, a.award_id),
    a.award_group,
    a.award_amount,
    a.canonical_url,
    a.source_artifact_id,
    a.reliability_tier,
    a.metric_version
from {{ ref('mart_federal_awards_by_district') }} a
where a.recipient_organization_id is not null
