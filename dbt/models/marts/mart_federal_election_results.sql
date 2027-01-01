-- Federal election candidate lines with party names and each vote round.
-- Grain: one row per candidate line (year, sheet, entry) x vote stage; a candidate line with no vote rows appears
-- once with stage = 'not_reported' (important for 2024 House and Senate, which are ballot-only). Only
-- kind = 'candidate' lines are included; totals, combined party lines and notes stay in fact.election_line.
-- state_fips uses the same postal -> FIPS map as ingestion (division_boundary.py). district_geoid maps House
-- districts onto the core.geography key scheme, including delegate districts (xx98). district_boundary_vintage
-- is the matching core.geography_boundary year: the first year of a Congress, except the 119th, which uses
-- TIGER 2024 (vintage 2024). Historical files hold voting districts, plus DC from the 115th, not territorial
-- delegates; the 2024 file holds all 441 districts. Party names join the state-level 2024 list or the
-- same-year national list (state is blank before 2024); fusion and write-in codes absent from the list stay
-- NULL. fec_ids stays as printed: linking candidates to people is blocked by the fec.election_results
-- person_join gate until a reviewed contract opens it, so no person_id is attached here.
{{ config(materialized='table') }}

with state_map (state, state_fips) as (
    values
        ('AL', '01'), ('AK', '02'), ('AZ', '04'), ('AR', '05'), ('CA', '06'), ('CO', '08'),
        ('CT', '09'), ('DE', '10'), ('DC', '11'), ('FL', '12'), ('GA', '13'), ('HI', '15'),
        ('ID', '16'), ('IL', '17'), ('IN', '18'), ('IA', '19'), ('KS', '20'), ('KY', '21'),
        ('LA', '22'), ('ME', '23'), ('MD', '24'), ('MA', '25'), ('MI', '26'), ('MN', '27'),
        ('MS', '28'), ('MO', '29'), ('MT', '30'), ('NE', '31'), ('NV', '32'), ('NH', '33'),
        ('NJ', '34'), ('NM', '35'), ('NY', '36'), ('NC', '37'), ('ND', '38'), ('OH', '39'),
        ('OK', '40'), ('OR', '41'), ('PA', '42'), ('RI', '44'), ('SC', '45'), ('SD', '46'),
        ('TN', '47'), ('TX', '48'), ('UT', '49'), ('VT', '50'), ('VA', '51'), ('WA', '53'),
        ('WV', '54'), ('WI', '55'), ('WY', '56'), ('AS', '60'), ('GU', '66'), ('MP', '69'),
        ('PR', '72'), ('VI', '78')
),
candidate_lines as (
    select
        l.year,
        l.sheet,
        l.entry,
        l.contest,
        l.kind,
        l.state,
        l.office,
        l.district,
        l.district_printed,
        l.term,
        l.name,
        l.first_name,
        l.last_name,
        l.party,
        l.incumbent,
        l.fec_ids,
        l.fec_id_printed,
        l.primary_winner,
        l.general_winner,
        l.electoral_votes,
        l.election_date,
        l.vacancy,
        l.notes,
        l.file_no,
        l.source_line,
        sm.state_fips
    from {{ source('fact', 'election_line') }} l
    left join state_map sm on sm.state = l.state
    where l.kind = 'candidate'
)
select
    l.year as election_year,
    l.sheet,
    l.entry,
    l.contest,
    l.office,
    l.state as state_abbr,
    l.state_fips,
    l.district,
    l.term,
    case
        when l.office = 'H' and l.district ~ '^[0-9]{2}$' then
            case
                when l.state_fips in ('11', '60', '66', '69', '72', '78') then l.state_fips || '98'
                else l.state_fips || l.district
            end
    end as district_geoid,
    case
        when l.office in ('H', 'S') and l.contest in ('congress', 'ballot')
            then ((l.year - 1786) / 2)::int
    end as elected_congress,
    case
        when l.office in ('H', 'S') and l.contest in ('congress', 'ballot') then
            case when l.year >= 2024 then 2024 else 1789 + 2 * ((l.year - 1788) / 2) end
    end as district_boundary_vintage,
    l.name,
    l.first_name,
    l.last_name,
    l.party,
    coalesce(p.party_name, pn.party_name) as party_name,
    l.incumbent,
    l.fec_ids,
    l.fec_id_printed,
    l.primary_winner,
    l.general_winner,
    l.electoral_votes,
    l.election_date,
    l.vacancy,
    l.notes,
    coalesce(v.stage, 'not_reported') as stage,
    v.votes,
    v.share,
    v.votes_printed,
    v.share_printed,
    v.stage is not null as has_vote_row,
    l.file_no,
    l.source_line,
    l.year || '|' || l.sheet || '|' || l.entry || '|' || coalesce(v.stage, 'not_reported') as election_result_key,
    'Candidate lines only. The files mark general winners only for 2012-2022 and primary winners only for 2020 and 2022; in other years the columns are NULL for everybody, which does not mean nobody won. 2024 House and Senate rows are contest=ballot with no vote rows (stage=not_reported). district_geoid is the core.geography key (state FIPS + district; 98 for territories; DC 1198). Join core.geography_boundary at district_boundary_vintage: historical vintages 2003-2023 cover voting districts (plus DC from 2017), not territorial delegates; vintage 2024 covers all 441. fec_ids is printed only: linking candidates to people is blocked by the fec.election_results person_join gate until a reviewed contract opens it; never join on names. One candidate can have several party lines, so group before adding votes. Winner marks are as published (W, W*, W (Runoff), WW, **), not normalized. Party names exist only where the printed code appears in the yearly party list; 2006 major-party lines print DEM/REP while that year''s list uses D/R.'::text as caveat
from candidate_lines l
left join {{ source('fact', 'election_party') }} p
    on p.year = l.year
    and p.state = l.state
    and p.code = l.party
left join {{ source('fact', 'election_party') }} pn
    on pn.year = l.year
    and pn.state = ''
    and pn.code = l.party
left join {{ source('fact', 'election_vote') }} v
    on v.year = l.year
    and v.sheet = l.sheet
    and v.entry = l.entry
