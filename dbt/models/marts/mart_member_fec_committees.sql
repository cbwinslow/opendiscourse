-- Official FEC candidate-to-committee linkage for Congressional members (Phase 10C).
-- Maps person_id -> official FEC principal/authorized/joint committee IDs (cmte_id)
-- strictly via core.person_identifier (namespace='fec') and stage.fec_row (ccl + cn).
-- Zero name-matching. Indexed on person_id for sub-10ms cold-tier DuckDB donor lookups.
{{ config(
    materialized='table',
    post_hook=[
        "CREATE INDEX IF NOT EXISTS mart_member_fec_committees_person_idx ON {{ this }} (person_id)",
        "CREATE INDEX IF NOT EXISTS mart_member_fec_committees_cmte_idx ON {{ this }} (committee_id)",
    ]
) }}

with fec_people as (
    select distinct
        pi.person_id,
        pi.external_id as fec_candidate_id
    from {{ source('core', 'person_identifier') }} pi
    where pi.namespace = 'fec'
),
bioguides as (
    select distinct on (person_id)
        person_id,
        external_id as bioguide_id
    from {{ source('core', 'person_identifier') }}
    where namespace = 'bioguide'
    order by person_id, external_id
),
ccl_links as (
    select
        nullif(trim(raw->>'cand_id'), '') as fec_candidate_id,
        nullif(trim(raw->>'cmte_id'), '') as committee_id,
        nullif(trim(raw->>'cmte_dsgn'), '') as committee_designation,
        cycle
    from {{ source('stage', 'fec_row') }}
    where family = 'ccl'
      and nullif(trim(raw->>'cand_id'), '') is not null
      and nullif(trim(raw->>'cmte_id'), '') is not null
),
cn_pcc as (
    select
        nullif(trim(raw->>'cand_id'), '') as fec_candidate_id,
        nullif(trim(raw->>'cand_pcc'), '') as committee_id,
        'P'::text as committee_designation,
        cycle
    from {{ source('stage', 'fec_row') }}
    where family = 'cn'
      and nullif(trim(raw->>'cand_id'), '') is not null
      and nullif(trim(raw->>'cand_pcc'), '') is not null
),
combined as (
    select * from ccl_links
    union all
    select * from cn_pcc
)
select
    fp.person_id,
    bg.bioguide_id,
    fp.fec_candidate_id,
    c.committee_id,
    min(c.committee_designation) as committee_designation,
    min(c.cycle) as earliest_cycle,
    max(c.cycle) as latest_cycle,
    count(distinct c.cycle) as cycles_linked,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from fec_people fp
join combined c
  on c.fec_candidate_id = fp.fec_candidate_id
left join bioguides bg
  on bg.person_id = fp.person_id
group by fp.person_id, bg.bioguide_id, fp.fec_candidate_id, c.committee_id
