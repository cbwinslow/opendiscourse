-- Unified evidence-backed federal politician overview (grain: person_id).
-- Combines career Congressional voting attendance & party agreement, sponsored
-- and enacted laws, current committee seats, U.S. Presidential/VP terms, and
-- multi-cycle FEC campaign finance summaries — strictly BioGuide-joined,
-- versioned, with explicit reliability_tier='established' and ZERO opaque
-- single scores or verdict labels.
{{ config(materialized='table') }}

with bioguides as (
    select distinct on (person_id)
        person_id,
        external_id as bioguide_id
    from {{ source('core', 'person_identifier') }}
    where namespace = 'bioguide'
    order by person_id, external_id
),
voting as (
    select
        person_id,
        count(distinct legislative_session) as congresses_voted,
        sum(total_recorded_votes) as career_recorded_votes,
        sum(attended_votes) as career_attended_votes,
        round(
            sum(attended_votes)::numeric / nullif(sum(total_recorded_votes), 0),
            4
        ) as career_attendance_rate,
        sum(party_agreement_matches) as career_party_matches,
        sum(party_agreement_denominator) as career_party_denominator,
        round(
            sum(party_agreement_matches)::numeric
            / nullif(sum(party_agreement_denominator), 0),
            4
        ) as career_party_agreement_rate,
        min(earliest_vote_at) as earliest_vote_at,
        max(latest_vote_at) as latest_vote_at
    from {{ ref('mart_member_voting_profile') }}
    group by person_id
),
legislative as (
    select
        person_id,
        sum(bills_sponsored) as career_bills_sponsored,
        sum(bills_cosponsored) as career_bills_cosponsored,
        sum(sponsored_enacted_laws) as career_sponsored_enacted_laws,
        sum(cosponsored_enacted_laws) as career_cosponsored_enacted_laws
    from {{ ref('mart_member_legislative_profile') }}
    group by person_id
),
committees as (
    select
        person_id,
        count(distinct committee_id) as current_committee_count
    from {{ ref('mart_member_current_committees') }}
    group by person_id
),
executives as (
    select
        person_id,
        count(*) as executive_term_count,
        string_agg(distinct role, ', ' order by role) as executive_roles
    from {{ ref('mart_executive_terms') }}
    group by person_id
),
finance as (
    select
        person_id,
        count(distinct cycle) as fec_cycles_reported,
        min(cycle) as earliest_fec_cycle,
        max(cycle) as latest_fec_cycle,
        sum(total_receipts) as fec_total_receipts,
        sum(total_disbursements) as fec_total_disbursements,
        sum(individual_contributions) as fec_individual_contributions,
        sum(pac_contributions) as fec_pac_contributions
    from {{ ref('mart_member_campaign_finance') }}
    group by person_id
),
federal_people as (
    select person_id from bioguides
    union
    select person_id from executives
)
select
    p.person_id,
    bg.bioguide_id,
    p.full_name,
    p.birthday,
    p.gender,
    coalesce(v.congresses_voted, 0) as congresses_voted,
    coalesce(v.career_recorded_votes, 0) as career_recorded_votes,
    coalesce(v.career_attended_votes, 0) as career_attended_votes,
    v.career_attendance_rate,
    v.career_party_agreement_rate,
    v.earliest_vote_at,
    v.latest_vote_at,
    coalesce(l.career_bills_sponsored, 0) as career_bills_sponsored,
    coalesce(l.career_bills_cosponsored, 0) as career_bills_cosponsored,
    coalesce(l.career_sponsored_enacted_laws, 0) as career_sponsored_enacted_laws,
    coalesce(l.career_cosponsored_enacted_laws, 0) as career_cosponsored_enacted_laws,
    coalesce(c.current_committee_count, 0) as current_committee_count,
    coalesce(e.executive_term_count, 0) as executive_term_count,
    e.executive_roles,
    coalesce(f.fec_cycles_reported, 0) as fec_cycles_reported,
    f.earliest_fec_cycle,
    f.latest_fec_cycle,
    coalesce(f.fec_total_receipts, 0) as fec_total_receipts,
    coalesce(f.fec_total_disbursements, 0) as fec_total_disbursements,
    coalesce(f.fec_individual_contributions, 0) as fec_individual_contributions,
    coalesce(f.fec_pac_contributions, 0) as fec_pac_contributions,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from federal_people fp
join {{ source('core', 'person') }} p
  on p.person_id = fp.person_id
left join bioguides bg
  on bg.person_id = fp.person_id
left join voting v
  on v.person_id = fp.person_id
left join legislative l
  on l.person_id = fp.person_id
left join committees c
  on c.person_id = fp.person_id
left join executives e
  on e.person_id = fp.person_id
left join finance f
  on f.person_id = fp.person_id
