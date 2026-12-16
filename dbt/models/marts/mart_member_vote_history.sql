-- Researcher drill-down view: one row per member vote with roll-call metadata,
-- versioned vote_kind, and linked bill identity (Phase 2).
with bioguides as (
    select distinct on (person_id)
        person_id,
        external_id as bioguide_id
    from {{ source('core', 'person_identifier') }}
    where namespace = 'bioguide'
    order by person_id, external_id
)
select
    mv.person_id,
    bg.bioguide_id,
    p.full_name,
    mv.party_at_vote,
    mv.state_at_vote,
    rc.roll_call_id,
    rc.jurisdiction,
    rc.legislative_session,
    rc.chamber,
    rc.roll_call_external_id,
    rc.occurred_at,
    rc.question,
    rc.vote_kind,
    rc.vote_kind_version,
    rc.result as roll_call_result,
    mv.position,
    mv.position_raw,
    b.bill_id,
    b.bill_type,
    b.bill_number,
    b.title as bill_title
from {{ ref('stg_member_votes') }} mv
join {{ ref('stg_roll_calls') }} rc
  on rc.roll_call_id = mv.roll_call_id
join {{ source('core', 'person') }} p
  on p.person_id = mv.person_id
left join bioguides bg
  on bg.person_id = mv.person_id
left join {{ ref('stg_bills') }} b
  on b.bill_id = rc.bill_id
