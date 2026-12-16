-- State/territory politician voting profile per member x jurisdiction x session x chamber (Phase 3C).
-- Covers all non-federal jurisdictions promoted from OpenStates into core/fact.
-- Attendance follows the same definition as federal profiles: share of recorded
-- roll calls listing the member where position <> 'not voting'.
{{ config(materialized='table') }}

with openstates_ids as (
    select distinct on (person_id)
        person_id,
        external_id as openstates_person_id
    from {{ source('core', 'person_identifier') }}
    where namespace = 'openstates'
    order by person_id, external_id
),
state_votes as (
    select
        mv.person_id,
        rc.jurisdiction,
        rc.legislative_session,
        coalesce(rc.chamber, 'legislature') as chamber,
        rc.occurred_at,
        mv.position
    from {{ ref('stg_member_votes') }} mv
    join {{ ref('stg_roll_calls') }} rc
      on rc.roll_call_id = mv.roll_call_id
    where rc.jurisdiction <> 'us'
),
aggregated as (
    select
        person_id,
        jurisdiction,
        legislative_session,
        chamber,
        count(*) as total_recorded_votes,
        count(*) filter (where position <> 'not voting') as attended_votes,
        count(*) filter (where position = 'yes') as yea_votes,
        count(*) filter (where position = 'no') as nay_votes,
        count(*) filter (where position = 'not voting') as not_voting_votes,
        count(*) filter (where position = 'other') as other_votes,
        min(occurred_at) as earliest_vote_at,
        max(occurred_at) as latest_vote_at
    from state_votes
    group by person_id, jurisdiction, legislative_session, chamber
)
select
    a.person_id,
    os.openstates_person_id,
    p.full_name,
    p.metadata->>'primary_party' as primary_party,
    a.jurisdiction,
    a.legislative_session,
    a.chamber,
    a.total_recorded_votes,
    a.attended_votes,
    round(a.attended_votes::numeric / nullif(a.total_recorded_votes, 0), 4) as attendance_rate,
    a.yea_votes,
    a.nay_votes,
    a.not_voting_votes,
    a.other_votes,
    a.earliest_vote_at,
    a.latest_vote_at,
    'v1'::text as metric_version
from aggregated a
join {{ source('core', 'person') }} p
  on p.person_id = a.person_id
left join openstates_ids os
  on os.person_id = a.person_id
