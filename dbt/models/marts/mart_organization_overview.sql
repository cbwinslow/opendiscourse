-- Unified canonical organization spine (Phase 8B).
-- Grain: one row per core.organization.organization_id.
-- Aggregates official identifiers across core.organization_identifier (ocd, ein, uei,
-- senate_lda_registrant, senate_lda_client, fec_cmte) and joins linked metrics from
-- IRS Form 990 nonprofits, Senate LDA lobbying filings, and USAspending federal awards
-- strictly by organization_id — never by name matching.
-- Carries explicit reliability_tier='established', metric_version='v2', and zero verdict labels.
{{ config(materialized='table') }}

with org_ids as (
    select
        organization_id,
        max(external_id) filter (where namespace = 'ocd') as ocd_id,
        max(external_id) filter (where namespace = 'ein') as ein,
        max(external_id) filter (where namespace = 'uei') as uei,
        max(external_id) filter (where namespace = 'senate_lda_registrant') as senate_lda_registrant_id,
        max(external_id) filter (where namespace = 'senate_lda_client') as senate_lda_client_id,
        max(external_id) filter (where namespace = 'fec_cmte') as fec_committee_id,
        count(distinct namespace) as identifier_namespace_count,
        array_agg(distinct namespace order by namespace) as identifier_namespaces
    from {{ source('core', 'organization_identifier') }}
    group by organization_id
),
nonprofit_stats as (
    select
        organization_id,
        filing_count as irs_990_filing_count,
        return_types as irs_990_return_types,
        earliest_tax_period as irs_990_earliest_tax_period,
        latest_tax_period as irs_990_latest_tax_period
    from {{ ref('mart_nonprofit_organizations') }}
),
lobbying_as_registrant as (
    select
        registrant_organization_id as organization_id,
        count(*) as lda_registrant_filing_count,
        coalesce(sum(lobbying_income), 0) as lda_registrant_total_income,
        min(filing_year) as lda_registrant_earliest_year,
        max(filing_year) as lda_registrant_latest_year
    from {{ ref('mart_lobbying_filings') }}
    where registrant_organization_id is not null
    group by 1
),
lobbying_as_client as (
    select
        client_organization_id as organization_id,
        count(*) as lda_client_filing_count,
        coalesce(sum(lobbying_expenses), 0) as lda_client_total_expenses,
        min(filing_year) as lda_client_earliest_year,
        max(filing_year) as lda_client_latest_year
    from {{ ref('mart_lobbying_filings') }}
    where client_organization_id is not null
    group by 1
),
award_stats as (
    select
        recipient_organization_id as organization_id,
        count(distinct award_key) as federal_award_count,
        -- USAspending's yearly measure: obligations, and for loans their cost to the government.
        coalesce(sum(coalesce(generated_pragmatic_obligations, obligated_amount)), 0) as federal_award_total_amount,
        coalesce(sum(loan_face_value), 0) as federal_loan_face_value,
        count(distinct agency_code) as federal_award_agency_count
    from {{ source('fact', 'federal_award_year') }}
    where recipient_organization_id is not null
    group by 1
)
select
    o.organization_id,
    o.name as organization_name,
    o.organization_type,
    o.jurisdiction_geoid,
    oi.ocd_id,
    oi.ein,
    oi.uei,
    oi.senate_lda_registrant_id,
    oi.senate_lda_client_id,
    oi.fec_committee_id,
    coalesce(oi.identifier_namespace_count, 0) as identifier_namespace_count,
    oi.identifier_namespaces,
    coalesce(np.irs_990_filing_count, 0) as irs_990_filing_count,
    np.irs_990_return_types,
    np.irs_990_earliest_tax_period,
    np.irs_990_latest_tax_period,
    coalesce(lr.lda_registrant_filing_count, 0) as lda_registrant_filing_count,
    coalesce(lr.lda_registrant_total_income, 0) as lda_registrant_total_income,
    lr.lda_registrant_earliest_year,
    lr.lda_registrant_latest_year,
    coalesce(lc.lda_client_filing_count, 0) as lda_client_filing_count,
    coalesce(lc.lda_client_total_expenses, 0) as lda_client_total_expenses,
    lc.lda_client_earliest_year,
    lc.lda_client_latest_year,
    coalesce(aw.federal_award_count, 0) as federal_award_count,
    coalesce(aw.federal_award_total_amount, 0) as federal_award_total_amount,
    coalesce(aw.federal_loan_face_value, 0) as federal_loan_face_value,
    coalesce(aw.federal_award_agency_count, 0) as federal_award_agency_count,
    (
        coalesce(np.irs_990_filing_count, 0)
        + coalesce(lr.lda_registrant_filing_count, 0)
        + coalesce(lc.lda_client_filing_count, 0)
        + coalesce(aw.federal_award_count, 0)
    ) as total_linked_evidence_records,
    'established'::text as reliability_tier,
    'v2'::text as metric_version
from {{ source('core', 'organization') }} o
left join org_ids oi on oi.organization_id = o.organization_id
left join nonprofit_stats np on np.organization_id = o.organization_id
left join lobbying_as_registrant lr on lr.organization_id = o.organization_id
left join lobbying_as_client lc on lc.organization_id = o.organization_id
left join award_stats aw on aw.organization_id = o.organization_id
