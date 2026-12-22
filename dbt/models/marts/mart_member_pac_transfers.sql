-- FEC pas2 committee activity about federal members, per person x cycle x committee x candidate id.
-- pas2 mixes money GIVEN to a candidate with money SPENT for or AGAINST one, so every amount is
-- split by FEC transaction type and there is deliberately no combined total:
--   24K/24Z contributions, 24C coordinated party spending, 24E/24A independent expenditures
--   supporting/opposing, 24F/24N communication costs for/against; anything else is other_amount.
-- Codes: https://www.fec.gov/campaign-finance-data/transaction-type-code-descriptions/
-- Memo rows (memo_cd = 'X') are excluded from amounts and counted in memo_transaction_count.
-- Only the newest staged archive per cycle is read; older artifact versions stay as evidence.
-- Joins FEC pas2 committee-to-candidate transfer rows (stage.fec_row, family='pas2')
-- strictly through official FEC candidate IDs in core.person_identifier (namespace='fec')
-- linked to BioGuide-identified members — NEVER name-matching.
-- Committee names come from FEC Committee Master (family='cm') by exact cmte_id.
-- Carries explicit reliability_tier='established', metric_version='v1', and zero verdict labels.
{{ config(materialized='table', indexes=[{'columns': ['person_id', 'cycle']}]) }}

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
latest_pas2_artifact as (
    -- One archive holds one family and cycle, so its first staged row identifies it.
    select distinct on (first_row.cycle)
        first_row.cycle,
        a.artifact_id
    from {{ source('ingest', 'artifact') }} a
    cross join lateral (
        select r.family, r.cycle, r.staged_at
        from {{ source('stage', 'fec_row') }} r
        where r.artifact_id = a.artifact_id
        order by r.source_ordinal
        limit 1
    ) first_row
    where a.dataset_id = 'fec.campaign_finance'
      and a.metadata->>'family' = 'pas2'
      and first_row.family = 'pas2'
    order by first_row.cycle, first_row.staged_at desc, a.artifact_id
),
pas2_rows as (
    select
        fc.person_id,
        r.cycle,
        r.raw->>'cmte_id' as committee_id,
        r.raw->>'cand_id' as fec_candidate_id,
        r.artifact_id,
        coalesce(r.raw->>'transaction_tp', '') as transaction_type,
        coalesce(r.raw->>'memo_cd', '') = 'X' as is_memo,
        case
            when (r.raw->>'transaction_amt') ~ '^-?[0-9]+(\.[0-9]+)?$'
            then (r.raw->>'transaction_amt')::numeric
            else 0
        end as amount,
        -- FEC publishes MMDDYYYY, which does not sort as text.
        regexp_replace(
            coalesce(r.raw->>'transaction_dt', ''),
            '^([0-9]{2})([0-9]{2})([0-9]{4})$',
            '\3-\1-\2'
        ) as transaction_date_iso
    from {{ source('stage', 'fec_row') }} r
    join latest_pas2_artifact la
      on la.cycle = r.cycle
     and la.artifact_id = r.artifact_id
    join fec_candidates fc
      on fc.fec_candidate_id = r.raw->>'cand_id'
    where r.family = 'pas2'
      and nullif(r.raw->>'cmte_id', '') is not null
),
pas2_dated as (
    select
        *,
        case
            when transaction_date_iso ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
             and pg_input_is_valid(transaction_date_iso, 'date')
            then transaction_date_iso::date
        end as transaction_date
    from pas2_rows
),
pas2_agg as (
    select
        person_id,
        cycle,
        committee_id,
        fec_candidate_id,
        artifact_id as source_artifact_id,
        count(*) filter (where not is_memo) as transaction_count,
        count(*) filter (where is_memo) as memo_transaction_count,
        coalesce(sum(amount) filter (where not is_memo and transaction_type in ('24K', '24Z')), 0)
            as contribution_amount,
        coalesce(sum(amount) filter (where not is_memo and transaction_type = '24C'), 0)
            as coordinated_party_amount,
        coalesce(sum(amount) filter (where not is_memo and transaction_type = '24E'), 0)
            as independent_support_amount,
        coalesce(sum(amount) filter (where not is_memo and transaction_type = '24A'), 0)
            as independent_oppose_amount,
        coalesce(sum(amount) filter (where not is_memo and transaction_type = '24F'), 0)
            as communication_support_amount,
        coalesce(sum(amount) filter (where not is_memo and transaction_type = '24N'), 0)
            as communication_oppose_amount,
        coalesce(sum(amount) filter (where not is_memo and transaction_type not in ('24K', '24Z', '24C', '24E', '24A', '24F', '24N')), 0)
            as other_amount,
        min(transaction_date) as earliest_transaction_date,
        max(transaction_date) as latest_transaction_date
    from pas2_dated
    group by 1, 2, 3, 4, 5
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
    a.memo_transaction_count,
    a.contribution_amount,
    a.coordinated_party_amount,
    a.independent_support_amount,
    a.independent_oppose_amount,
    a.communication_support_amount,
    a.communication_oppose_amount,
    a.other_amount,
    a.earliest_transaction_date,
    a.latest_transaction_date,
    a.source_artifact_id,
    'established'::text as reliability_tier,
    'v2'::text as metric_version
from pas2_agg a
join {{ source('core', 'person') }} p
  on p.person_id = a.person_id
left join bioguides bg
  on bg.person_id = a.person_id
left join latest_committee cm
  on cm.cycle = a.cycle
 and cm.committee_id = a.committee_id
