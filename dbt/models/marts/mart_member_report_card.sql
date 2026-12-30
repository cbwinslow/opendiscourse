-- The approved measures of the member report card (docs/research/2026-12-29-member-report-card-measures.md): one row per member, chamber, Congress and measure.
-- No total, grade or rank. `value` is a share (0-1) where `denominator` is a count of chances, a plain count where `unit` is 'count', and a scale position for 'left_right_position'.
-- `peer_median` is the middle member of the same chamber, party and Congress. `comparison` says whether the two may be compared, and if not, why. Peers leave out delegates,
-- independents, members listed on fewer than half of the chamber's roll calls, and members whose own record is too thin for the measure. A member without bills counts as zero.
{{ config(materialized='table', indexes=[{'columns': ['person_id', 'congress']}, {'columns': ['congress', 'chamber', 'measure']}]) }}

with listed as (
    -- a member who changed party within a Congress has two rows: the one with more votes stands for both, and `also_listed_as` names the other party
    select distinct on (v.person_id, v.congress, v.chamber)
        v.person_id, v.congress, v.chamber, v.state_abbrev as state, case v.party_code when 100 then 'D' when 200 then 'R' else 'I' end as party,
        v.state_abbrev in ('AS', 'DC', 'GU', 'MP', 'PR', 'VI') as is_delegate, v.nominate_dim1, v.nominate_number_of_votes,
        concat(case when bool_or(v.party_code = 100) over seat then 'D' end, case when bool_or(v.party_code = 200) over seat then 'R' end,
            case when bool_or(v.party_code not in (100, 200)) over seat then 'I' end) as parties
    from {{ ref('stg_voteview_members') }} v
    where v.congress >= 93 and v.chamber in ('house', 'senate') and v.person_id is not null
    window seat as (partition by v.person_id, v.congress, v.chamber)
    order by v.person_id, v.congress, v.chamber, v.nominate_number_of_votes desc nulls last, v.icpsr desc
),
seats as (
    select * from listed
    union all
    -- Voteview lists a delegate or resident commissioner only for a Congress in which they voted in the Committee of the Whole; the published terms give the others.
    -- A term counts for a Congress it overlaps by more than ten days. The parties of Puerto Rico count as neither Democratic nor Republican.
    (select distinct on (m.person_id, g.congress)
        m.person_id, g.congress, 'house', m.metadata->>'state', case m.metadata->>'party' when 'Democrat' then 'D' when 'Republican' then 'R' else 'I' end, true, null, null, null
    from {{ source('core', 'membership') }} m
    join {{ source('core', 'organization_identifier') }} o on o.organization_id = m.organization_id and o.namespace = 'ocd'
        and o.external_id = 'ocd-organization/24af4233-d9b5-5933-91b2-51d29f721037'  -- the U.S. House
    cross join generate_series(93, (select max(congress) from listed)) as g (congress)
    where m.role = 'representative' and m.metadata->>'state' in ('AS', 'DC', 'GU', 'MP', 'PR', 'VI')
        and least(coalesce(m.end_date, 'infinity'), make_date(1789 + 2 * g.congress, 1, 3)) > greatest(m.start_date, make_date(1787 + 2 * g.congress, 1, 3)) + 10
        and not exists (select 1 from listed l where l.person_id = m.person_id and l.congress = g.congress and l.chamber = 'house')
    order by m.person_id, g.congress, m.start_date desc)
),
voting as (
    select person_id, legislative_session::int as congress, chamber, total_recorded_votes, not_voting_votes, split_party_matches, split_party_denominator
    from {{ ref('mart_member_voting_profile') }}
),
bills as materialized (
    select bill_id, congress, case left(bill_type, 1) when 'h' then 'house' else 'senate' end as chamber, sponsor_person_id, sponsor_party, other_party_cosponsors,
        reported_on is not null or discharged_on is not null as left_committee, passed_house_on is not null or passed_senate_on is not null as passed, became_law_on is not null as became_law
    from {{ ref('mart_federal_bill_progress') }}
    where can_become_law
),
sponsored as (
    select sponsor_person_id as person_id, congress, chamber, count(*) as introduced, count(*) filter (where left_committee) as left_committee, count(*) filter (where passed) as passed,
        count(*) filter (where became_law) as became_law, count(*) filter (where other_party_cosponsors > 0) as with_other_party
    from bills where sponsor_person_id is not null group by 1, 2, 3
),
cosponsored as (
    select s.person_id, b.congress, b.chamber, count(distinct b.bill_id) as bills, count(distinct b.bill_id) filter (where b.sponsor_party = 'D') as of_democrats,
        count(distinct b.bill_id) filter (where b.sponsor_party = 'R') as of_republicans
    from {{ source('core', 'bill_sponsorship') }} s join bills b on b.bill_id = s.bill_id
    where s.role = 'cosponsor' and s.person_id is not null group by 1, 2, 3
),
members as (
    select s.*, v.total_recorded_votes, v.not_voting_votes, v.split_party_matches, v.split_party_denominator,
        -- roll calls that list the member; before 1989 only the votes Voteview scored are known
        coalesce(v.total_recorded_votes, s.nominate_number_of_votes, 0)
            >= 0.5 * max(coalesce(v.total_recorded_votes, s.nominate_number_of_votes, 0)) over (partition by s.congress, s.chamber) as is_full_term,
        coalesce(b.introduced, 0) as introduced, coalesce(b.left_committee, 0) as left_committee, coalesce(b.passed, 0) as passed, coalesce(b.became_law, 0) as became_law,
        coalesce(b.with_other_party, 0) as with_other_party, coalesce(c.bills, 0) as cosponsored,
        case s.party when 'D' then coalesce(c.of_republicans, 0) when 'R' then coalesce(c.of_democrats, 0) end as cosponsored_other_party
    from seats s
    left join voting v using (person_id, congress, chamber)
    left join sponsored b using (person_id, congress, chamber)
    left join cosponsored c using (person_id, congress, chamber)
),
measured as (
    select m.person_id, m.congress, m.chamber, m.party, m.parties, m.state, m.is_delegate, m.is_full_term, x.measure, x.measure_order, x.unit, x.numerator, x.denominator, x.position, x.minimum, x.needs_party,
        x.reliability_tier, null::text as fec_candidate_id, null::int as election_cycle
    from members m
    cross join lateral (values
        ('votes_missed', 1, 'share', m.not_voting_votes::numeric, m.total_recorded_votes::numeric, null::numeric, 100, false, 'established'),
        ('voted_with_party', 2, 'share', m.split_party_matches, m.split_party_denominator, null, 50, true, 'established'),
        ('bills_introduced', 3, 'count', m.introduced, null, null, 0, false, 'established'),
        ('bills_left_committee', 4, 'count', m.left_committee, null, null, 0, false, 'established'),
        ('bills_passed_a_chamber', 5, 'count', m.passed, null, null, 0, false, 'established'),
        ('bills_became_law', 6, 'count', m.became_law, null, null, 0, false, 'established'),
        ('own_bills_with_other_party_cosponsor', 7, 'share', m.with_other_party, m.introduced, null, 5, true, 'established'),
        ('cosponsored_bills_of_other_party', 8, 'share', m.cosponsored_other_party, m.cosponsored, null, 20, true, 'established'),
        ('left_right_position', 9, 'scale', null, m.nominate_number_of_votes, m.nominate_dim1::numeric, 20, false, 'estimated')
    ) as x (measure, measure_order, unit, numerator, denominator, position, minimum, needs_party, reliability_tier)
    union all
    -- money of the election that filled the House in this Congress; that cycle is closed. A member with two candidate numbers has two sets of rows.
    select s.person_id, s.congress, s.chamber, s.party, s.parties, s.state, s.is_delegate, true, y.measure, y.measure_order, 'share', y.amount, f.total_receipts, null, 1, false,
        'established', f.fec_candidate_id, f.cycle::int
    from seats s
    join {{ ref('mart_member_campaign_finance') }} f
      on f.person_id = s.person_id and f.cycle::int = 1786 + 2 * s.congress and left(f.fec_candidate_id, 1) = case s.chamber when 'house' then 'H' else 'S' end
    cross join lateral (values
        ('money_from_people', 10, f.individual_contributions), ('money_from_pacs', 11, f.pac_contributions),
        ('money_from_party', 12, f.party_contributions), ('money_from_candidate', 13, f.candidate_contributions + f.candidate_loans)
    ) as y (measure, measure_order, amount)
),
judged as (
    select m.*,
        case m.unit when 'count' then m.numerator when 'scale' then m.position else m.numerator / nullif(m.denominator, 0) end as raw_value,
        case
            when m.needs_party and m.party = 'I' then 'not_applicable'
            when m.unit = 'share' and coalesce(m.denominator, 0) = 0 or m.unit = 'scale' and m.position is null then 'no_record'
            when m.is_delegate then 'delegate'
            when m.party = 'I' then 'independent'
            when coalesce(m.denominator, 0) < m.minimum then 'too_few'
            when not m.is_full_term then 'part_term'
            else 'compared'
        end as comparison
    from measured m
),
peers as (
    select congress, chamber, party, measure, percentile_cont(0.5) within group (order by raw_value) as peer_median, count(distinct person_id) as peer_members
    from judged where comparison = 'compared' group by 1, 2, 3, 4
)
select
    j.person_id, p.full_name, j.congress, j.chamber, j.party, nullif(translate(j.parties, j.party, ''), '') as also_listed_as, j.state, j.measure, j.measure_order, j.unit,
    case when j.comparison <> 'not_applicable' then j.numerator end as numerator, case when j.comparison <> 'not_applicable' then j.denominator end as denominator,
    case when j.comparison <> 'not_applicable' then round(j.raw_value, 4) end as value,
    case when j.comparison = 'compared' then round(r.peer_median::numeric, 4) end as peer_median, case when j.comparison = 'compared' then r.peer_members end as peer_members,
    j.comparison, j.fec_candidate_id, j.election_cycle, j.reliability_tier, 'v1'::text as metric_version
from judged j
join {{ source('core', 'person') }} p on p.person_id = j.person_id
left join peers r on r.congress = j.congress and r.chamber = j.chamber and r.party = j.party and r.measure = j.measure
