-- Current federal committee and subcommittee assignments per member (Phase 2).
-- Explicitly labelled coverage_scope = 'current_only' because upstream
-- unitedstates/congress-legislators publishes current assignments only.
select
    ca.person_id,
    ca.bioguide as bioguide_id,
    p.full_name,
    c.committee_id,
    c.thomas_key,
    c.parent_thomas_key,
    c.kind as committee_kind,
    c.chamber as committee_chamber,
    c.name as committee_name,
    ca.party as committee_party_side,
    ca.rank as committee_rank,
    ca.title as committee_title,
    'current_only'::text as coverage_scope,
    ca.loaded_at
from {{ source('core', 'committee_assignment') }} ca
join {{ source('core', 'committee') }} c
  on c.committee_id = ca.committee_id
join {{ source('core', 'person') }} p
  on p.person_id = ca.person_id
