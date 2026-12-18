-- Canonical EIN-keyed nonprofit / NGO registry built from IRS Form 990 filings (Phase 7B).
-- Links every nonprofit strictly by official 9-digit EIN in core.organization_identifier
-- so NGOs can bridge cleanly to federal grants (USAspending) without name-matching.
{{ config(materialized='table') }}

with ein_orgs as (
    select
        o.organization_id,
        oi.external_id as ein,
        o.name as organization_name
    from {{ source('core', 'organization') }} o
    join {{ source('core', 'organization_identifier') }} oi
      on oi.organization_id = o.organization_id
     and oi.namespace = 'ein'
),
filings as (
    select
        nullif(d.metadata->>'organization_id', '')::uuid as organization_id,
        count(*) as filing_count,
        string_agg(distinct d.metadata->>'return_type', ', ' order by d.metadata->>'return_type') as return_types,
        max(d.metadata->>'tax_period') as latest_tax_period,
        min(d.metadata->>'tax_period') as earliest_tax_period
    from {{ source('core', 'document') }} d
    where d.document_type = 'irs_form_990'
    group by 1
)
select
    e.organization_id,
    e.ein,
    e.organization_name,
    coalesce(f.filing_count, 0) as filing_count,
    f.return_types,
    f.earliest_tax_period,
    f.latest_tax_period,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from ein_orgs e
left join filings f
  on f.organization_id = e.organization_id
