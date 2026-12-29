-- Every dated step of a bill, for all jurisdictions: actions, recorded votes, amendments, texts, summaries and cost estimates. One row per step.
-- Read one bill at a time (`where bill_id = ...`, or jurisdiction, legislative_session, bill_type and bill_number), `order by occurred_on, kind_order, step_order`.
-- It is a view: always current, quick for one bill, slow over all of them.
--   * Order: `step_order` is the publisher's own order within a day. Congress.gov lists newest first; states differ, so a state bill's direction is read from its dates.
--     Both orders are watched by the check `newest-action-first`. An amendment's file gives its worded lines and its numeric ones as two lists, so on one day the numeric come first.
--     The order between two kinds on one day is a convention (`kind_order`), not evidence of which came first. `occurred_at` is filled only where a clock time is published.
--   * Repeats: Congress.gov lists many steps twice, once under the Library of Congress's numeric stage codes. Both are kept; `is_repeat` marks a numeric line whose words
--     another line of the same day already gives, so `not is_repeat` loses nothing. Spacing and punctuation are ignored. Numeric lines worded differently
--     stay unmarked: about two in ten of a bill's, most of an amendment's.
--     A recorded vote is also described by an action line. A text published in several formats is one row.
--   * Days are days in Washington. Some dates are stored as midnight UTC and others as midnight Eastern, so each is converted on its own terms.
--   * A federal text without a published date has no `occurred_on` and sorts last. State documents (OpenStates gives them no date) are left out.
--   * A summary is dated by the stage it describes, not by the day it was written.
{{ config(materialized='view') }}

{% set eastern_day = "(case when (%s at time zone 'UTC')::time = '00:00' then %s at time zone 'UTC' else %s at time zone 'America/New_York' end)::date" %}
{% set letters = "regexp_replace(%s, '[^A-Za-z0-9]', '', 'g')" %}
{% set key = "b.bill_id, b.jurisdiction, b.legislative_session, b.bill_type, b.bill_number" %}

select {{ key }}, (a.action_date at time zone 'UTC')::date as occurred_on, null::timestamptz as occurred_at, 'action'::text as kind, 1 as kind_order,
    (case when b.jurisdiction = 'us' or d.newest_first then -a.source_ordinal else a.source_ordinal end)::bigint as step_order,
    null::text as chamber, a.description, a.metadata->>'action_code' as action_code,
    (b.jurisdiction = 'us' and coalesce(a.metadata->>'action_code', '') ~ '^[0-9]+$' and exists (
        select 1 from {{ source('core', 'bill_action') }} w
        where w.bill_id = a.bill_id and w.action_date = a.action_date and coalesce(w.metadata->>'action_code', '') !~ '^[0-9]+$' and position(nullif({{ letters | replace('%s', 'w.description') }}, '') in {{ letters | replace('%s', 'a.description') }}) > 0
    )) as is_repeat,
    null::uuid as roll_call_id, null::text as result, null::integer as yea_total, null::integer as nay_total, null::text as amendment_type, null::text as amendment_number,
    null::text as url, 'core.bill_action'::text as source_table, 'established'::text as reliability_tier, 'v1'::text as metric_version
from {{ source('core', 'bill') }} b
cross join lateral (
    select x.first_day < x.last_day and
        (select min(n.source_ordinal) from {{ source('core', 'bill_action') }} n where n.bill_id = b.bill_id and n.action_date = x.last_day)
        < (select max(o.source_ordinal) from {{ source('core', 'bill_action') }} o where o.bill_id = b.bill_id and o.action_date = x.first_day) as newest_first
    from (select min(m.action_date) as first_day, max(m.action_date) as last_day from {{ source('core', 'bill_action') }} m where m.bill_id = b.bill_id and b.jurisdiction <> 'us') x
) d
join {{ source('core', 'bill_action') }} a on a.bill_id = b.bill_id

union all
select {{ key }}, coalesce(r.action_date, (r.occurred_at at time zone 'UTC')::date), case when r.action_time_etz is not null then r.occurred_at end, 'vote', 2, r.roll_number,
    r.chamber, coalesce(nullif(r.vote_question_text, ''), r.question), null, false, r.roll_call_id, coalesce(nullif(r.vote_result, ''), r.result), r.yea_total, r.nay_total, null, r.amendment_number,
    null, 'core.roll_call', 'established', 'v1'
from {{ source('core', 'bill') }} b
join {{ source('core', 'roll_call') }} r on r.bill_id = b.bill_id

union all
select {{ key }}, {{ eastern_day | replace('%s', 'm.submitted_at') }}, null, 'amendment_submitted', 3, null, m.chamber, coalesce(nullif(m.purpose, ''), nullif(m.description, ''), 'Amendment submitted'),
    null, false, null, null, null, null, m.amendment_type, m.amendment_number, null, 'core.bill_amendment', 'established', 'v1'
from {{ source('core', 'bill') }} b
join {{ source('core', 'bill_amendment') }} m on m.bill_id = b.bill_id

union all
select {{ key }}, v.action_date, case when v.action_time ~ '^[0-2][0-9]:[0-5][0-9]:[0-5][0-9]$' then (v.action_date + v.action_time::time) at time zone 'America/New_York' end,
    'amendment_action', 4, -v.entry, m.chamber, v.text, v.action_code,
    coalesce(v.action_code, '') ~ '^[0-9]+$' and exists (
        select 1 from {{ source('core', 'amendment_action') }} w
        where w.amendment_congress = v.amendment_congress and w.amendment_type = v.amendment_type and w.amendment_number = v.amendment_number
            and w.action_date = v.action_date and coalesce(w.action_code, '') !~ '^[0-9]+$' and position(nullif({{ letters | replace('%s', 'w.text') }}, '') in {{ letters | replace('%s', 'v.text') }}) > 0
    ), null, null, null, null,
    m.amendment_type, m.amendment_number, null, 'core.amendment_action', 'established', 'v1'
from {{ source('core', 'bill') }} b
join {{ source('core', 'bill_amendment') }} m on m.bill_id = b.bill_id
join {{ source('core', 'amendment_action') }} v using (amendment_congress, amendment_type, amendment_number)

union all  -- an amendment whose own actions are not loaded: the last one, from the bill's file
select {{ key }}, m.latest_action_date, null, 'amendment_action', 4, null, m.chamber, m.latest_action_text, null, false, null, null, null, null,
    m.amendment_type, m.amendment_number, null, 'core.bill_amendment', 'established', 'v1'
from {{ source('core', 'bill') }} b
join {{ source('core', 'bill_amendment') }} m on m.bill_id = b.bill_id
where m.latest_action_date is not null
    and not exists (
        select 1 from {{ source('core', 'amendment_action') }} v
        where v.amendment_congress = m.amendment_congress and v.amendment_type = m.amendment_type and v.amendment_number = m.amendment_number
    )

union all
select {{ key }}, t.published_on, null, 'text', 5, null, null, t.version, null, false, null, null, null, null, null, null, t.url, 'core.document', 'established', 'v1'
from {{ source('core', 'bill') }} b
cross join lateral (
    select min({{ eastern_day | replace('%s', 'c.published_at') }}) as published_on,
        coalesce(min(c.metadata->>'version_code'), 'Text version ' || min(c.version_code)) as version,
        (array_agg(c.canonical_url order by c.document_type, c.canonical_url))[1] as url
    from {{ source('core', 'bill_document') }} bd
    join {{ source('core', 'document') }} c on c.document_id = bd.document_id
    where bd.bill_id = b.bill_id and bd.relation in ('text', 'text_version')
    group by coalesce(regexp_replace(c.canonical_url, '^.*/|\.[a-z]+$', '', 'g'), c.document_id::text)
) t
where b.jurisdiction = 'us'

union all
select {{ key }}, s.action_date, null, 'summary', 6, s.source_ordinal, null, 'Summary: ' || coalesce(s.action_description, 'version ' || s.version_code), null, false, null, null, null, null, null, null,
    null, 'core.bill_summary', 'established', 'v1'
from {{ source('core', 'bill') }} b
join {{ source('core', 'bill_summary') }} s on s.bill_id = b.bill_id

union all
select {{ key }}, (e.published_at at time zone 'America/New_York')::date, e.published_at, 'cost_estimate', 7, null, null, e.title, null, false, null, null, null, null, null, null,
    e.source_url, 'core.bill_cbo_cost_estimate', 'established', 'v1'
from {{ source('core', 'bill') }} b
join {{ source('core', 'bill_cbo_cost_estimate') }} e on e.bill_id = b.bill_id
