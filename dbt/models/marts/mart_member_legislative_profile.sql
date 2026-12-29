-- Federal member legislative sponsorship & enacted-law summary per member x Congress (Phase 2).
-- Counts distinct bills sponsored and cosponsored by each BioGuide-linked person,
-- plus how many became law, by the official action codes (mart_federal_bill_progress), not by core.bill_law, which
-- names H.R. 766 of the 119th for the law S. 766 became and lacks bills signed days ago (v2). Includes simple and concurrent resolutions.
{{ config(materialized='table') }}

with enacted_bills as (
    select bill_id
    from {{ ref('mart_federal_bill_progress') }}
    where became_law_on is not null
),
member_bills as (
    select distinct
        bs.person_id,
        b.legislative_session,
        bs.bill_id,
        bs.role,
        b.introduced_date,
        (eb.bill_id is not null) as is_enacted_law
    from {{ source('core', 'bill_sponsorship') }} bs
    join {{ ref('stg_bills') }} b
      on b.bill_id = bs.bill_id
    left join enacted_bills eb
      on eb.bill_id = bs.bill_id
    where bs.person_id is not null
      and b.jurisdiction = 'us'
),
bioguides as (
    select distinct on (person_id)
        person_id,
        external_id as bioguide_id
    from {{ source('core', 'person_identifier') }}
    where namespace = 'bioguide'
    order by person_id, external_id
),
aggregated as (
    select
        person_id,
        legislative_session,
        count(distinct bill_id) filter (where role = 'sponsor') as bills_sponsored,
        count(distinct bill_id) filter (where role = 'cosponsor') as bills_cosponsored,
        count(distinct bill_id) filter (where role = 'sponsor' and is_enacted_law) as sponsored_enacted_laws,
        count(distinct bill_id) filter (where role = 'cosponsor' and is_enacted_law) as cosponsored_enacted_laws,
        min(introduced_date) as earliest_bill_date,
        max(introduced_date) as latest_bill_date
    from member_bills
    group by person_id, legislative_session
)
select
    a.person_id,
    bg.bioguide_id,
    p.full_name,
    a.legislative_session,
    a.bills_sponsored,
    a.bills_cosponsored,
    a.sponsored_enacted_laws,
    a.cosponsored_enacted_laws,
    a.earliest_bill_date,
    a.latest_bill_date,
    'v2'::text as metric_version
from aggregated a
join {{ source('core', 'person') }} p
  on p.person_id = a.person_id
left join bioguides bg
  on bg.person_id = a.person_id
