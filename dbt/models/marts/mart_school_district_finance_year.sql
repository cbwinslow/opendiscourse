-- Public school system finances (Census F-33) joined to SAIPE school-district child poverty, one row per
-- year x state_fips x system_id. Finance amounts are in thousands of dollars; v33 is fall membership (pupils).
-- The poverty join uses year, state_fips, and the last five digits of a valid 7-digit nces_id whose first two
-- digits equal state_fips. school_district_geoid is that valid nces_id for joining core.geography. Unmatched
-- systems keep their finance rows with NULL poverty fields and a match status; a year with no poverty file
-- reports no_poverty_data_for_year before any nces_id reason. 1993 and 1994 are samples in 9 and 7 states with
-- weight; never sum raw figures for those years or across systems (agencies and districts pay each other, so
-- total/local revenue and total spending double-count). Federal and state revenue add up safely. No poverty
-- district file exists for 1992-1994, 1996 or 1998; the 2025 poverty file has no finance rows yet.
{{ config(materialized='table') }}

with finance as (
    select
        s.*,
        case
            when s.nces_id ~ '^[0-9]{7}$' and left(s.nces_id, 2) = s.state_fips
                then right(s.nces_id, 5)
        end as poverty_district_id
    from {{ source('fact', 'school_finance') }} s
),
poverty_years as (
    select distinct year
    from {{ source('fact', 'poverty_school_district') }}
)
select
    f.year,
    f.state_fips,
    f.system_id,
    f.nces_id,
    case
        when f.nces_id ~ '^[0-9]{7}$' and left(f.nces_id, 2) = f.state_fips then f.nces_id
    end as school_district_geoid,
    f.name as district_name,
    f.county_fips,
    f.government_type,
    f.school_level,
    f.cbsa,
    f.csa,
    f.data_year,
    f.weight,
    f.v33 as pupils,
    f.totalrev as total_revenue_thousands,
    f.tfedrev as federal_revenue_thousands,
    f.tstrev as state_revenue_thousands,
    f.tlocrev as local_revenue_thousands,
    f.totalexp as total_expenditure_thousands,
    f.tcurelsc as current_spending_thousands,
    f.tcurinst as instruction_spending_thousands,
    f.tcurssvc as support_services_spending_thousands,
    f.tcuroth as other_current_spending_thousands,
    f.tcapout as capital_outlay_thousands,
    round(f.totalrev * 1000.0 / nullif(f.v33, 0), 2) as total_revenue_per_pupil_dollars,
    round(f.totalexp * 1000.0 / nullif(f.v33, 0), 2) as total_expenditure_per_pupil_dollars,
    round(f.tcurelsc * 1000.0 / nullif(f.v33, 0), 2) as current_spending_per_pupil_dollars,
    round(f.tcurinst * 1000.0 / nullif(f.v33, 0), 2) as instruction_spending_per_pupil_dollars,
    round(f.tfedrev * 1000.0 / nullif(f.v33, 0), 2) as federal_revenue_per_pupil_dollars,
    round(f.tstrev * 1000.0 / nullif(f.v33, 0), 2) as state_revenue_per_pupil_dollars,
    round(f.tlocrev * 1000.0 / nullif(f.v33, 0), 2) as local_revenue_per_pupil_dollars,
    p.district_id as poverty_district_id,
    p.name as poverty_name,
    p.population as poverty_population,
    p.children_5_17,
    p.poor_children_5_17,
    round(p.poor_children_5_17::numeric / nullif(p.children_5_17, 0), 4) as child_poverty_rate,
    case
        when p.district_id is not null then 'matched'
        when py.year is null then 'no_poverty_data_for_year'
        when f.nces_id is null then 'no_nces_id'
        when not (f.nces_id ~ '^[0-9]{7}$' and left(f.nces_id, 2) = f.state_fips) then 'invalid_nces_id'
        else 'not_in_poverty_file'
    end as poverty_match_status,
    f.year || '|' || f.state_fips || '|' || f.system_id as district_year_key,
    'Finance amounts are in thousands of dollars; per-pupil columns are dollars and are NULL when pupils is zero (33,297 rows). 1993 and 1994 are samples in 9 and 7 states with weight (including 11 and 258 zero weights); never sum raw totals or local revenue across systems because agencies and districts double-count. Grain is year x state x system_id: 10 year-state-nces_id groups have two systems, so nces_id is not unique within a year. Poverty joins require a valid 7-digit nces_id matching state_fips; unmatched rows keep finance data with NULL poverty fields. poverty_match_status checks no_poverty_data_for_year before no_nces_id or invalid_nces_id. school_district_geoid joins core.geography school_district_combined; 13,005 of 14,077 systems in 2024 match. A 2025 poverty file exists with no finance rows.'::text as caveat
from finance f
left join {{ source('fact', 'poverty_school_district') }} p
    on p.year = f.year
    and p.state_fips = f.state_fips
    and p.district_id = f.poverty_district_id
left join poverty_years py
    on py.year = f.year
