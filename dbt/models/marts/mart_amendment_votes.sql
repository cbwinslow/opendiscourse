-- One row per roll call that decided an amendment and the amendment, with the bill or treaty it would change. The amendment's own record names the roll call.
-- Clerks' House files give only a running number within the bill, so nothing is matched on that.
-- For some votes (all of September 2017 on H.R. 3354) the publisher prints the number only in the action's text. It is read from there, and used only when the printed
-- tally equals the recorded one. A motion to reconsider also names a vote, an earlier one, but prints no tally, so it is left out.
with printed as materialized (  -- first, or the text would be searched once for every roll call of the year
    select v.amendment_congress, v.amendment_type, v.amendment_number, v.entry, v.text, extract(year from v.action_date)::int as vote_year,
        case when h.parts is not null then 'house' else 'senate' end as chamber, coalesce(h.parts, s.parts)::int[] as parts
    from {{ source('core', 'amendment_action') }} v
    left join lateral regexp_match(v.text, '(\d+) ?- ?(\d+)[^()]*\(Roll [Nn]o\. (\d+)\)') as h (parts) on true
    left join lateral regexp_match(v.text, 'Vote\. (\d+) ?- ?(\d+)\. Record Vote Number: (\d+)') as s (parts) on true
    where v.vote_roll is null and (v.text ilike '%(roll no. %' or v.text like '%. Record Vote Number: %') and (h.parts is not null or s.parts is not null)
),
named as (
    select v.amendment_congress, v.amendment_type, v.amendment_number, v.entry, v.text, r.roll_call_id
    from {{ source('core', 'amendment_action') }} v
    join {{ source('core', 'roll_call') }} r
        on r.jurisdiction = 'us' and r.legislative_session = v.vote_congress::text and r.chamber = v.vote_chamber
        and left(r.congress_session, 1) = v.vote_session::text and r.roll_number = v.vote_roll
    union all
    select p.amendment_congress, p.amendment_type, p.amendment_number, p.entry, p.text, r.roll_call_id
    from printed p
    join {{ source('core', 'roll_call') }} r
        on r.jurisdiction = 'us' and r.legislative_session = p.amendment_congress::text and r.chamber = p.chamber and r.roll_year = p.vote_year
        and r.roll_number = p.parts[3] and r.yea_total = p.parts[1] and r.nay_total = p.parts[2]
)
select distinct on (r.roll_call_id, a.amendment_type, a.amendment_number)
    r.roll_call_id, r.legislative_session, r.chamber, r.congress_session, r.roll_number, r.occurred_at, r.vote_result, r.yea_total, r.nay_total,
    a.amendment_congress, a.amendment_type, a.amendment_number, a.bill_id, a.treaty_congress, a.treaty_number, coalesce(a.purpose, a.description) as amendment_purpose, a.sponsor_bioguide_id,
    v.text as action_text
from named v
join {{ source('core', 'bill_amendment') }} a using (amendment_congress, amendment_type, amendment_number)
join {{ source('core', 'roll_call') }} r using (roll_call_id)
order by r.roll_call_id, a.amendment_type, a.amendment_number, v.entry
