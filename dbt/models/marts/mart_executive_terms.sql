-- U.S. Presidential and Vice-Presidential terms linked to Congressional history (Phase 4C).
-- Connects executive officeholders in core.membership (ocd-organization/us-executive)
-- to their federal voting and bill-sponsorship records by person_id / BioGuide ID.
{{ config(materialized='view') }}

with bioguides as (
    select distinct on (person_id)
        person_id,
        external_id as bioguide_id
    from {{ source('core', 'person_identifier') }}
    where namespace = 'bioguide'
    order by person_id, external_id
),
govtracks as (
    select distinct on (person_id)
        person_id,
        external_id as govtrack_id
    from {{ source('core', 'person_identifier') }}
    where namespace = 'govtrack'
    order by person_id, external_id
),
congress_votes as (
    select
        person_id,
        sum(total_recorded_votes) as congress_recorded_votes,
        sum(attended_votes) as congress_attended_votes,
        min(earliest_vote_at) as earliest_congress_vote_at,
        max(latest_vote_at) as latest_congress_vote_at
    from {{ ref('mart_member_voting_profile') }}
    group by person_id
),
congress_bills as (
    select
        person_id,
        sum(bills_sponsored) as congress_bills_sponsored,
        sum(bills_cosponsored) as congress_bills_cosponsored,
        sum(sponsored_enacted_laws) as congress_bills_enacted
    from {{ ref('mart_member_legislative_profile') }}
    group by person_id
)
select
    m.membership_id,
    m.person_id,
    bg.bioguide_id,
    gt.govtrack_id,
    p.full_name,
    m.role,
    m.start_date,
    m.end_date,
    m.metadata->>'party' as party,
    m.metadata->>'how' as how_took_office,
    coalesce(cv.congress_recorded_votes, 0) as congress_recorded_votes,
    coalesce(cv.congress_attended_votes, 0) as congress_attended_votes,
    cv.earliest_congress_vote_at,
    cv.latest_congress_vote_at,
    coalesce(cb.congress_bills_sponsored, 0) as congress_bills_sponsored,
    coalesce(cb.congress_bills_cosponsored, 0) as congress_bills_cosponsored,
    coalesce(cb.congress_bills_enacted, 0) as congress_bills_enacted,
    'v1'::text as metric_version
from {{ source('core', 'membership') }} m
join {{ source('core', 'organization_identifier') }} oi
  on oi.organization_id = m.organization_id
 and oi.namespace = 'ocd'
 and oi.external_id = 'ocd-organization/us-executive'
join {{ source('core', 'person') }} p
  on p.person_id = m.person_id
left join bioguides bg
  on bg.person_id = m.person_id
left join govtracks gt
  on gt.person_id = m.person_id
left join congress_votes cv
  on cv.person_id = m.person_id
left join congress_bills cb
  on cb.person_id = m.person_id
