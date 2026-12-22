-- Federal member PAC-to-candidate transfer summary per person x cycle x committee (Phase 8B).
-- Joins FEC pas2 committee-to-candidate transfer rows (stage.fec_row, family='pas2')
-- strictly through official FEC candidate IDs in core.person_identifier (namespace='fec')
-- linked to BioGuide-identified members — NEVER name-matching.
-- Committee names come from FEC Committee Master (family='cm') by exact cmte_id.
-- Carries explicit reliability_tier='established', metric_version='v1', and zero verdict labels.
{{ config(materialized='table') }}

with bioguides as (
    select distinct on (person_id)
        person_id,
        external_id as bioguide_id
    from {{ source('core', 'person_identifier') }}
    where namespace = 'bioguide'
    order by person_id, external_id
),
latest_committee as (
    select distinct on (r.cycle, r.raw->>'cmte_id')
        r.cycle,
        r.raw->>'cmte_id' as committee_id,
        nullif(r.raw->>'cmte_nm', '') as committee_name,
        nullif(r.raw->>'cmte_tp', '') as committee_type,
        nullif(r.raw->>'connected_org_nm', '') as connected_org_name
    from {{ source('stage', 'fec_row') }} r
    where r.family = 'cm'
      and nullif(r.raw->>'cmte_id', '') is not null
    order by r.cycle, r.raw->>'cmte_id', r.staged_at desc
),
fec_candidates as (
    select distinct
        person_id,
        external_id as fec_candidate_id
    from {{ source('core', 'person_identifier') }}
    where namespace = 'fec'
),
pas2_agg as (
    select
        fc.person_id,
        r.cycle,
        r.raw->>'cmte_id' as committee_id,
        r.raw->>'cand_id' as fec_candidate_id,
        count(*) as transaction_count,
        coalesce(
            sum(
                case
                    when (r.raw->>'transaction_amt') ~ '^-?[0-9]+(\.[0-9]+)?$'
                    then (r.raw->>'transaction_amt')::numeric
                    else 0
                end
            ),
            0
        ) as total_amount,
        min(nullif(r.raw->>'transaction_dt', '')) as earliest_transaction_dt,
        max(nullif(r.raw->>'transaction_dt', '')) as latest_transaction_dt,
        (array_agg(r.artifact_id order by r.staged_at desc))[1] as source_artifact_id
    from {{ source('stage', 'fec_row') }} r
    join fec_candidates fc
      on fc.fec_candidate_id = r.raw->>'cand_id'
    where r.family = 'pas2'
      and nullif(r.raw->>'cmte_id', '') is not null
      and nullif(r.raw->>'cand_id', '') is not null
    group by 1, 2, 3, 4
)
select
    a.person_id,
    bg.bioguide_id,
    p.full_name,
    a.cycle,
    a.fec_candidate_id,
    a.committee_id,
    cm.committee_name,
    cm.committee_type,
    cm.connected_org_name,
    a.transaction_count,
    a.total_amount,
    a.earliest_transaction_dt,
    a.latest_transaction_dt,
    a.source_artifact_id,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from pas2_agg a
join {{ source('core', 'person') }} p
  on p.person_id = a.person_id
left join bioguides bg
  on bg.person_id = a.person_id
left join latest_committee cm
  on cm.cycle = a.cycle
 and cm.committee_id = a.committee_id
