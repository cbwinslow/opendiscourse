-- One row per roll call that decided an amendment of 1981-2002, with the bill or treaty it would change. The amendment's own record names the roll
-- call. Clerks' House files give only a running number within the bill, so nothing is matched on that.
select distinct on (r.roll_call_id, a.amendment_type, a.amendment_number)
    r.roll_call_id, r.legislative_session, r.chamber, r.congress_session, r.roll_number, r.occurred_at, r.vote_result, r.yea_total, r.nay_total,
    a.amendment_congress, a.amendment_type, a.amendment_number, a.bill_id, a.treaty_congress, a.treaty_number, coalesce(a.purpose, a.description) as amendment_purpose, a.sponsor_bioguide_id,
    v.text as action_text
from {{ source('core', 'amendment_action') }} v
join {{ source('core', 'bill_amendment') }} a using (amendment_congress, amendment_type, amendment_number)
join {{ source('core', 'roll_call') }} r
    on r.jurisdiction = 'us' and r.legislative_session = v.vote_congress::text and r.chamber = v.vote_chamber
    and left(r.congress_session, 1) = v.vote_session::text and r.roll_number = v.vote_roll
order by r.roll_call_id, a.amendment_type, a.amendment_number, v.entry
