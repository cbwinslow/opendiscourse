-- Federal politician voting profile per member x Congress x chamber (Phase 2).
-- Implements the exact definitions in _bmad-output/specs/spec-voting-first-redesign/SPEC.md:
--   - Attendance: share of recorded roll calls where position <> 'not voting'
--     ('Present' counts as attending; only roll calls listing the member count).
--   - Party agreement: share of yes/no votes matching the strict majority of the
--     member's party on that roll call (ties, elections, and lone-member parties excluded).
--     Democrats and Republicans only: two or three independents are not a party (v2).
--   - State: the House Clerk prints 'XX' for delegates; Voteview has the territory (v2).
--   - Split-party agreement: same, restricted to roll calls where D and R majorities differ.
-- Every metric carries metric_version, explicit denominators, and data-date bounds.
{{ config(materialized='table') }}

with party_roll_tallies as (
    select
        mv.roll_call_id,
        mv.party_at_vote as party,
        count(*) filter (where mv.position = 'yes') as party_yes,
        count(*) filter (where mv.position = 'no') as party_no
    from {{ ref('stg_member_votes') }} mv
    where mv.party_at_vote in ('D', 'R')
      and mv.position in ('yes', 'no')
    group by mv.roll_call_id, mv.party_at_vote
),
party_majorities as (
    select
        roll_call_id,
        party,
        case
            when (party_yes + party_no) >= 2 and party_yes > party_no then 'yes'
            when (party_yes + party_no) >= 2 and party_no > party_yes then 'no'
            else null
        end as party_majority_position
    from party_roll_tallies
),
split_party_rolls as (
    select
        d.roll_call_id,
        (
            d.party_majority_position is not null
            and r.party_majority_position is not null
            and d.party_majority_position <> r.party_majority_position
        ) as is_split_party
    from party_majorities d
    join party_majorities r
      on r.roll_call_id = d.roll_call_id
    where d.party = 'D'
      and r.party = 'R'
),
scored_votes as (
    select
        mv.person_id,
        rc.legislative_session,
        rc.chamber,
        rc.occurred_at,
        rc.vote_kind,
        mv.position,
        mv.party_at_vote,
        mv.state_at_vote,
        pm.party_majority_position,
        coalesce(sp.is_split_party, false) as is_split_party,
        (
            coalesce(rc.vote_kind, 'other') <> 'election'
            and mv.position in ('yes', 'no')
            and pm.party_majority_position is not null
        ) as party_comparable,
        (
            coalesce(rc.vote_kind, 'other') <> 'election'
            and mv.position in ('yes', 'no')
            and pm.party_majority_position is not null
            and mv.position = pm.party_majority_position
        ) as party_agreed
    from {{ ref('stg_member_votes') }} mv
    join {{ ref('stg_roll_calls') }} rc
      on rc.roll_call_id = mv.roll_call_id
    left join party_majorities pm
      on pm.roll_call_id = mv.roll_call_id
     and pm.party = mv.party_at_vote
    left join split_party_rolls sp
      on sp.roll_call_id = mv.roll_call_id
    where rc.jurisdiction = 'us'
      and rc.chamber in ('house', 'senate')
),
bioguides as (
    select distinct on (person_id)
        person_id,
        external_id as bioguide_id
    from {{ source('core', 'person_identifier') }}
    where namespace = 'bioguide'
    order by person_id, external_id
),
territories as (
    select distinct on (person_id, congress) person_id, congress, state_abbrev
    from {{ source('core', 'voteview_member') }}
    where chamber = 'house' and person_id is not null and state_abbrev in ('AS', 'DC', 'GU', 'MP', 'PR', 'VI')
    order by person_id, congress, state_abbrev
),
aggregated as (
    select
        person_id,
        legislative_session,
        chamber,
        mode() within group (order by party_at_vote) as primary_party,
        mode() within group (order by state_at_vote) as primary_state,
        count(*) as total_recorded_votes,
        count(*) filter (where position <> 'not voting') as attended_votes,
        count(*) filter (where position = 'yes') as yea_votes,
        count(*) filter (where position = 'no') as nay_votes,
        count(*) filter (where position = 'not voting') as not_voting_votes,
        count(*) filter (where position = 'other') as other_votes,
        count(*) filter (where vote_kind = 'passage') as passage_votes,
        count(*) filter (where vote_kind = 'amendment') as amendment_votes,
        count(*) filter (where vote_kind = 'procedural') as procedural_votes,
        count(*) filter (where vote_kind = 'nomination') as nomination_votes,
        count(*) filter (where party_agreed) as party_agreement_matches,
        count(*) filter (where party_comparable) as party_agreement_denominator,
        count(*) filter (where party_agreed and is_split_party) as split_party_matches,
        count(*) filter (where party_comparable and is_split_party) as split_party_denominator,
        min(occurred_at) as earliest_vote_at,
        max(occurred_at) as latest_vote_at
    from scored_votes
    group by person_id, legislative_session, chamber
)
select
    a.person_id,
    bg.bioguide_id,
    p.full_name,
    a.legislative_session,
    a.chamber,
    a.primary_party,
    case when a.primary_state = 'XX' then coalesce(t.state_abbrev, 'XX') else a.primary_state end as primary_state,
    a.total_recorded_votes,
    a.attended_votes,
    round(a.attended_votes::numeric / nullif(a.total_recorded_votes, 0), 4) as attendance_rate,
    a.yea_votes,
    a.nay_votes,
    a.not_voting_votes,
    a.other_votes,
    a.passage_votes,
    a.amendment_votes,
    a.procedural_votes,
    a.nomination_votes,
    a.party_agreement_matches,
    a.party_agreement_denominator,
    round(
        a.party_agreement_matches::numeric / nullif(a.party_agreement_denominator, 0),
        4
    ) as party_agreement_rate,
    a.split_party_matches,
    a.split_party_denominator,
    round(
        a.split_party_matches::numeric / nullif(a.split_party_denominator, 0),
        4
    ) as split_party_agreement_rate,
    a.earliest_vote_at,
    a.latest_vote_at,
    'v2'::text as metric_version
from aggregated a
join {{ source('core', 'person') }} p
  on p.person_id = a.person_id
left join bioguides bg
  on bg.person_id = a.person_id
left join territories t
  on t.person_id = a.person_id
 and t.congress = a.legislative_session::int
