-- Unified cross-layer bill & summary overview (grain: bill_id, Work Order #5 foundation).
-- Exposes federal, state/territory, and municipal bills with official titles,
-- the newest plain-language summary (federal: Congressional Research Service, HTML as published), sponsorship counts,
-- linked roll-call counts, and enacted law status (core.bill_law or NYC law_number).
{{ config(materialized='view') }}

with laws as (
    select
        bl.bill_id,
        count(*) as enacted_law_count,
        string_agg(distinct bl.law_number, ', ' order by bl.law_number) as enacted_law_numbers
    from {{ source('core', 'bill_law') }} bl
    join {{ source('core', 'bill') }} lb on lb.bill_id = bl.bill_id
    where split_part(bl.law_number, '-', 1) = lb.legislative_session  -- the publisher's files for three bills also name a law of another Congress
    group by bl.bill_id
),
sponsorships as (
    select
        bill_id,
        count(*) filter (where role = 'sponsor') as sponsor_count,
        count(*) filter (where role = 'cosponsor') as cosponsor_count
    from {{ source('core', 'bill_sponsorship') }}
    group by bill_id
),
roll_calls as (
    select
        bill_id,
        count(*) as linked_roll_call_count
    from {{ source('core', 'roll_call') }}
    where bill_id is not null
    group by bill_id
)
select
    b.bill_id,
    b.jurisdiction,
    case
        when b.jurisdiction = 'us' then 'federal'
        when b.jurisdiction like '%\_%' escape '\' then 'local'
        else 'state'
    end as government_layer,
    b.legislative_session,
    b.bill_type,
    b.bill_number,
    b.title,
    b.introduced_date,
    b.latest_action_date,
    b.latest_action,
    coalesce(
        b.metadata->>'summary', b.metadata->>'crs_summary',
        (select s.text from {{ source('core', 'bill_summary') }} s where s.bill_id = b.bill_id order by s.action_date desc nulls last, s.source_ordinal desc limit 1)
    ) as plain_language_summary,
    coalesce(l.enacted_law_count, 0) as enacted_law_count,
    coalesce(l.enacted_law_numbers, b.metadata->>'law_number') as enacted_law_number,
    (coalesce(l.enacted_law_count, 0) > 0 or nullif(b.metadata->>'law_number', '') is not null) as is_enacted_law,
    coalesce(s.sponsor_count, 0) as sponsor_count,
    coalesce(s.cosponsor_count, 0) as cosponsor_count,
    coalesce(rc.linked_roll_call_count, 0) as linked_roll_call_count,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from {{ source('core', 'bill') }} b
left join laws l
  on l.bill_id = b.bill_id
left join sponsorships s
  on s.bill_id = b.bill_id
left join roll_calls rc
  on rc.bill_id = b.bill_id
