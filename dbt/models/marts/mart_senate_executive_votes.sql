-- One row per Senate roll call on a nomination or a treaty, with the record it was about. The Senate prints a nomination's citation
-- without "PN" (1272-11) and a treaty as the Congress that received it, its number and a letter for a part (105-1(A)).
select
    r.roll_call_id, r.legislative_session, r.roll_number, r.occurred_at, r.vote_kind, r.question, r.vote_result, r.yea_total, r.nay_total,
    'nomination' as record_kind, r.document_number, n.congress as record_congress, n.number as record_number, n.part as nomination_part,
    null::text as treaty_suffix, n.description as subject, n.organization, n.received_date as sent_date, n.latest_action_text
from {{ source('core', 'roll_call') }} r
left join {{ source('core', 'nomination') }} n on n.congress = r.legislative_session::int and n.citation = 'PN' || r.document_number
where r.jurisdiction = 'us' and r.chamber = 'senate' and r.document_type = 'PN'
union all
select
    r.roll_call_id, r.legislative_session, r.roll_number, r.occurred_at, r.vote_kind, r.question, r.vote_result, r.yea_total, r.nay_total,
    'treaty', r.document_number, t.congress_received, t.number, null, t.suffix,
    (select min(title) from {{ source('core', 'treaty_title') }} s where (s.congress_received, s.number, s.suffix) = (t.congress_received, t.number, t.suffix)),
    t.topic, t.transmitted_date, null
from {{ source('core', 'roll_call') }} r
left join {{ source('core', 'treaty') }} t
    on r.document_number = t.congress_received || '-' || t.number || case when t.suffix <> '' then '(' || t.suffix || ')' else '' end
where r.jurisdiction = 'us' and r.chamber = 'senate' and r.document_type = 'Treaty Doc.'
