-- Federal member campaign finance summary per person x FEC cycle (Phase 5A).
-- Joins FEC House/Senate current campaign summaries (stage.fec_row, family='webl')
-- strictly through official FEC candidate IDs in core.person_identifier (namespace='fec')
-- linked to BioGuide-identified members — NEVER name-matching.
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
latest_webl as (
    select distinct on (r.cycle, r.raw->>'cand_id')
        r.cycle,
        r.artifact_id,
        r.raw->>'cand_id' as fec_candidate_id,
        r.raw->>'cand_name' as fec_candidate_name,
        r.raw->>'cand_ici' as incumbent_challenger_status,
        r.raw->>'cand_pty_affiliation' as fec_party,
        r.raw->>'cand_office_st' as office_state,
        r.raw->>'cand_office_district' as office_district,
        nullif(r.raw->>'cvg_end_dt', '') as coverage_end_date_raw,
        coalesce(nullif(r.raw->>'ttl_receipts', '')::numeric, 0) as total_receipts,
        coalesce(nullif(r.raw->>'ttl_disb', '')::numeric, 0) as total_disbursements,
        coalesce(nullif(r.raw->>'coh_bop', '')::numeric, 0) as cash_on_hand_start,
        coalesce(nullif(r.raw->>'coh_cop', '')::numeric, 0) as cash_on_hand_end,
        coalesce(nullif(r.raw->>'ttl_indiv_contrib', '')::numeric, 0) as individual_contributions,
        coalesce(nullif(r.raw->>'other_pol_cmte_contrib', '')::numeric, 0) as pac_contributions,
        coalesce(nullif(r.raw->>'pol_pty_contrib', '')::numeric, 0) as party_contributions,
        coalesce(nullif(r.raw->>'cand_contrib', '')::numeric, 0) as candidate_contributions,
        coalesce(nullif(r.raw->>'cand_loans', '')::numeric, 0) as candidate_loans,
        coalesce(nullif(r.raw->>'other_loans', '')::numeric, 0) as other_loans,
        coalesce(nullif(r.raw->>'debts_owed_by', '')::numeric, 0) as debts_owed_by,
        coalesce(nullif(r.raw->>'indiv_refunds', '')::numeric, 0) as individual_refunds,
        coalesce(nullif(r.raw->>'cmte_refunds', '')::numeric, 0) as committee_refunds
    from {{ source('stage', 'fec_row') }} r
    where r.family = 'webl'
      and nullif(r.raw->>'cand_id', '') is not null
    order by r.cycle, r.raw->>'cand_id', r.staged_at desc
)
select
    pi.person_id,
    bg.bioguide_id,
    p.full_name,
    w.cycle,
    w.fec_candidate_id,
    w.fec_candidate_name,
    w.incumbent_challenger_status,
    w.fec_party,
    w.office_state,
    w.office_district,
    w.coverage_end_date_raw,
    w.total_receipts,
    w.total_disbursements,
    w.cash_on_hand_start,
    w.cash_on_hand_end,
    w.individual_contributions,
    w.pac_contributions,
    w.party_contributions,
    w.candidate_contributions,
    w.candidate_loans,
    w.other_loans,
    w.debts_owed_by,
    w.individual_refunds,
    w.committee_refunds,
    w.artifact_id as source_artifact_id,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from latest_webl w
join {{ source('core', 'person_identifier') }} pi
  on pi.namespace = 'fec'
 and pi.external_id = w.fec_candidate_id
join {{ source('core', 'person') }} p
  on p.person_id = pi.person_id
left join bioguides bg
  on bg.person_id = pi.person_id
