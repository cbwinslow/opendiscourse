-- One row per federal bill or resolution since 1973: its topic, sponsor, cosponsors by party, and how far it got.
-- How far it got comes only from the Library of Congress's numeric action codes, which are the same for every Congress; the wording changes.
-- A law is read from codes 36000 and 41000, or from a last action that is a law number (three laws of the 94th Congress have no code). It is not read
-- from core.bill_law: GovInfo's file for H.R. 766 of the 119th names the law that S. 766 became. Party is the one printed beside the name.
-- `law_numbers` are the numbers core.bill_law holds for the bill's own Congress; GovInfo's files for three bills also name a law of another Congress. A joint resolution
-- can hold two. A bill signed days ago has no number yet: `law_number_status` says so, apart from an old law whose number we have not recorded.
-- Not seen here: text of one bill that was enacted inside another. A bill that "died" may have become law that way.
{{ config(materialized='table', indexes=[{'columns': ['bill_id'], 'unique': true}, {'columns': ['congress', 'policy_area']}, {'columns': ['sponsor_bioguide_id', 'congress']}]) }}

with bills as (
    select bill_id, legislative_session::int as congress, bill_type, bill_number, title, introduced_date, latest_action_date, latest_action,
        case when latest_action ~* '^(became )?(public|private) law' then latest_action_date end as law_named_on
    from {{ source('core', 'bill') }}
    where jurisdiction = 'us' and legislative_session ~ '^[0-9]+$'
),
milestones as (
    select
        a.bill_id,
        min(a.action_date) filter (where a.code in ('5000', '14000'))::date as reported_on,
        min(a.action_date) filter (where a.code in ('5500', '14500'))::date as discharged_on,
        min(a.action_date) filter (where a.code = '8000')::date as passed_house_on,
        min(a.action_date) filter (where a.code = '17000')::date as passed_senate_on,
        min(a.action_date) filter (where a.code = '28000')::date as sent_to_president_on,
        min(a.action_date) filter (where a.code in ('30000', '31000'))::date as vetoed_on,
        min(a.action_date) filter (where a.code in ('36000', '41000'))::date as became_law_on
    from (
        select x.bill_id, x.action_date, x.metadata->>'action_code' as code
        from {{ source('core', 'bill_action') }} x
        where x.metadata->>'action_code' in ('5000', '5500', '8000', '14000', '14500', '17000', '28000', '30000', '31000', '36000', '41000')
    ) a
    group by a.bill_id
),
people as (
    select
        s.bill_id, s.role, s.member_external_id as bioguide_id, s.person_id,
        substring(coalesce(s.metadata->>'full_name', s.metadata->>'name') from '\[([A-Z]+)-[A-Z]{2}') as party,
        substring(coalesce(s.metadata->>'full_name', s.metadata->>'name') from '\[[A-Z]+-([A-Z]{2})') as state
    from {{ source('core', 'bill_sponsorship') }} s
    where s.member_namespace = 'bioguide'
),
sponsor as (
    select distinct on (bill_id) bill_id, bioguide_id, person_id, party, state
    from people where role = 'sponsor' order by bill_id, bioguide_id
),
cosponsors as (
    select bill_id, count(distinct bioguide_id) as cosponsors,
        count(distinct bioguide_id) filter (where party = 'D') as democratic_cosponsors,
        count(distinct bioguide_id) filter (where party = 'R') as republican_cosponsors
    from people where role = 'cosponsor' group by bill_id
),
topics as (
    select bill_id, min(label) as policy_area
    from {{ source('core', 'bill_subject') }}
    where external_id like 'policy-area:%' or metadata->>'kind' = 'policy_area'
    group by bill_id
),
laws as (
    select l.bill_id, string_agg(distinct l.law_number, ', ' order by l.law_number) as law_numbers
    from {{ source('core', 'bill_law') }} l
    join bills b on b.bill_id = l.bill_id and split_part(l.law_number, '-', 1) = b.congress::text
    group by l.bill_id
)
select
    b.bill_id, b.congress, b.bill_type, b.bill_number, b.title, b.bill_type in ('hr', 's', 'hjres', 'sjres') as can_become_law, t.policy_area,
    s.bioguide_id as sponsor_bioguide_id, s.person_id as sponsor_person_id, s.party as sponsor_party, s.state as sponsor_state,
    coalesce(c.cosponsors, 0) as cosponsors, coalesce(c.democratic_cosponsors, 0) as democratic_cosponsors, coalesce(c.republican_cosponsors, 0) as republican_cosponsors,
    case s.party when 'D' then coalesce(c.republican_cosponsors, 0) when 'R' then coalesce(c.democratic_cosponsors, 0) end as other_party_cosponsors,
    b.introduced_date as introduced_on, m.reported_on, m.discharged_on, m.passed_house_on, m.passed_senate_on, m.sent_to_president_on, m.vetoed_on, coalesce(m.became_law_on, b.law_named_on) as became_law_on,
    case
        when coalesce(m.became_law_on, b.law_named_on) is not null then 'became_law'
        when m.vetoed_on is not null then 'vetoed'
        when m.sent_to_president_on is not null then 'sent_to_president'
        when m.passed_house_on is not null and m.passed_senate_on is not null then 'passed_both_chambers'
        when m.passed_house_on is not null or m.passed_senate_on is not null then 'passed_one_chamber'
        when m.reported_on is not null or m.discharged_on is not null then 'left_committee'
        else 'introduced'
    end as furthest_stage,
    coalesce(m.became_law_on, b.law_named_on) - b.introduced_date as days_to_law, (l.bill_id is not null) as law_recorded, l.law_numbers,
    case
        when coalesce(m.became_law_on, b.law_named_on) is null then null
        when l.bill_id is not null then 'numbered'
        when b.latest_action ~* '^signed by president' then 'signed_number_pending'
        else 'number_not_recorded'
    end as law_number_status, b.latest_action_date, b.latest_action,
    'established'::text as reliability_tier, 'v1'::text as metric_version
from bills b
left join milestones m on m.bill_id = b.bill_id
left join sponsor s on s.bill_id = b.bill_id
left join cosponsors c on c.bill_id = b.bill_id
left join topics t on t.bill_id = b.bill_id
left join laws l on l.bill_id = b.bill_id
