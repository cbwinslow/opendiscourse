-- Unified per-person evidence timeline (Phase 8A). One row per evidence item
-- keyed by core.person.person_id, which is itself resolved only through official
-- identifiers (BioGuide, FEC). Domains: vote, bill_sponsorship, committee_seat,
-- campaign_finance, hearing_roster (listed on a hearing record, not
-- proof of attendance), floor_speech (Congressional Record granule naming the
-- member as speaker by BioGuide id). House Clerk financial disclosures are deliberately absent:
-- they carry no BioGuide bridge, so they cannot be attached to a person without
-- name matching. canonical_url is null where the source supplies none; the row
-- then keeps source_artifact_id and source_record_id instead of an invented URL.
{{ config(materialized='view') }}

select
    v.person_id,
    'vote'::text as domain,
    v.roll_call_id::text as source_record_id,
    v.occurred_at,
    coalesce(v.bill_title, v.question) as title,
    v.position as role,
    null::numeric as amount,
    null::text as canonical_url,
    rc.source_artifact_id,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from {{ ref('mart_member_vote_history') }} v
join {{ source('core', 'roll_call') }} rc on rc.roll_call_id = v.roll_call_id

union all

select
    s.person_id,
    'bill_sponsorship'::text,
    s.bill_sponsorship_id::text,
    b.introduced_date::timestamptz,
    b.title,
    s.role,
    null::numeric,
    null::text,
    s.source_artifact_id,
    'established'::text,
    'v1'::text
from {{ source('core', 'bill_sponsorship') }} s
join {{ source('core', 'bill') }} b on b.bill_id = s.bill_id
where s.person_id is not null

union all

select
    c.person_id,
    'committee_seat'::text,
    c.committee_id::text,
    null::timestamptz,
    c.committee_name,
    c.committee_title,
    null::numeric,
    null::text,
    null::uuid,
    'established'::text,
    'v1'::text
from {{ ref('mart_member_current_committees') }} c

union all

select
    f.person_id,
    'campaign_finance'::text,
    f.fec_candidate_id || ':' || f.cycle::text,
    null::timestamptz,
    'FEC candidate summary, cycle ' || f.cycle::text,
    f.incumbent_challenger_status,
    f.total_receipts,
    null::text,
    f.source_artifact_id,
    f.reliability_tier,
    f.metric_version
from {{ ref('mart_member_campaign_finance') }} f

union all

select
    h.person_id,
    'hearing_roster'::text,
    h.package_id,
    h.published_at,
    h.hearing_title,
    h.roster_role,
    null::numeric,
    h.canonical_url,
    h.source_artifact_id,
    h.reliability_tier,
    h.metric_version
from {{ ref('mart_hearing_roster') }} h
where h.person_id is not null

union all

select
    f.person_id,
    'floor_speech'::text,
    f.granule_id,
    f.published_at,
    f.title,
    f.speaker_role,
    null::numeric,
    f.canonical_url,
    f.source_artifact_id,
    f.reliability_tier,
    f.metric_version
from {{ ref('mart_floor_speeches') }} f
where f.person_id is not null
