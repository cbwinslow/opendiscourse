-- The report card has one row per measure, and compares no delegate or independent with a party. Returns the rows that break this.
select person_id, congress, chamber, measure, 'given twice' as problem
from {{ ref('mart_member_report_card') }}
group by person_id, congress, chamber, measure, fec_candidate_id
having count(*) > 1
union all
select person_id, congress, chamber, measure, 'a delegate or independent compared with a party'
from {{ ref('mart_member_report_card') }}
where comparison = 'compared' and (party = 'I' or state in ('AS', 'DC', 'GU', 'MP', 'PR', 'VI'))
