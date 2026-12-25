-- One row per county and year since 1969 with the main national figures side by side: income, population, poverty, health insurance, homes, jobs,
-- unemployment, tax returns and moves. An empty figure means the source has none for that county and year; it is never a zero. Codes are the ones the sources
-- printed that year, so Connecticut appears as counties and, in newer releases, as planning regions. BEA joins some Virginia counties with their
-- independent cities under codes of its own (51901 and up). Unemployment is the yearly average on today's areas: Connecticut's old counties have none.
-- Dollars are not adjusted for inflation.
with bea as not materialized (
    select geo_fips, geo_name, line_code, first_year, "values"
    from {{ source('fact', 'regional_economy') }}
    where table_name = 'CAINC1' and geo_fips not like '%000'
),
-- Census revises old years with each release, so every year comes from the newest series that covers it.
population as not materialized (
    select state_fips, county_fips, extract(year from estimate_date)::int as year, name, popestimate as population, series_end
    from {{ source('fact', 'county_population_age_sex') }}
    where estimate_kind = 'estimate' and (series_end = 2025 or (series_end = 2020 and estimate_date < '2020-01-01'))
    union all
    select state_fips, county_fips, extract(year from estimate_date)::int, name, tot_pop, series_end
    from {{ source('fact', 'county_population_group') }}
    where estimate_kind = 'estimate' and series_end = 2010 and estimate_date < '2010-01-01' and age_group = 99
),
-- One text column holds the code, so a question about one county reads only that county.
codes as (
    select geo_fips as geoid, (first_year + n)::int as year
    from bea cross join lateral generate_series(0, cardinality("values") - 1) n
    where line_code = 2 and "values"[n + 1] is not null
    union
    select state_fips || county_fips, extract(year from estimate_date)::int from {{ source('fact', 'county_population_age_sex') }}
    where estimate_kind = 'estimate'
    union
    select state_fips || county_fips, year::int from {{ source('fact', 'poverty_estimate') }} where county_fips <> '000'
    union
    select state_fips || county_fips, year from population where series_end = 2010
),
places as (
    select geoid, left(geoid, 2) as state_fips, right(geoid, 3) as county_fips, year from codes
)
select
    c.geoid as county_geoid, c.state_fips, c.county_fips, c.year,
    coalesce(s.name, p.name, b2.geo_name) as name,
    p.population, p.series_end as population_series,
    b2."values"[c.year - b2.first_year + 1]::bigint as bea_population,
    b1."values"[c.year - b1.first_year + 1]::bigint as personal_income_thousands,
    b3."values"[c.year - b3.first_year + 1]::bigint as personal_income_per_person,
    s.median_income as median_household_income, s.poor, s.poor_pct, s.poor_0_17, s.poor_0_17_pct,
    h.uninsured as uninsured_under_65, h.uninsured_pct as uninsured_under_65_pct,
    j.annual_avg_emplvl as jobs, j.annual_avg_estabs as establishments, j.total_annual_wages, j.avg_annual_pay,
    b.one_unit_homes + b.two_units_homes + b.three_four_units_homes + b.five_plus_units_homes as homes_permitted,
    v.hpi as house_price_index, v.change_pct as house_price_change_pct,
    i.n1 as tax_returns, i.a00100 as adjusted_gross_income_thousands,
    m.people_in, m.people_out, m.people_in - m.people_out as people_net,
    u.labor_force, u.unemployed, u.unemployment_rate
from places c
left join population p using (state_fips, county_fips, year)
left join bea b1 on b1.geo_fips = c.geoid and b1.line_code = 1
left join bea b2 on b2.geo_fips = c.geoid and b2.line_code = 2
left join bea b3 on b3.geo_fips = c.geoid and b3.line_code = 3
left join {{ source('fact', 'poverty_estimate') }} s on s.year = c.year and s.state_fips = c.state_fips and s.county_fips = c.county_fips
left join {{ source('fact', 'health_insurance_estimate') }} h
    on h.year = c.year and h.state_fips = c.state_fips and h.county_fips = c.county_fips
    and (h.agecat, h.racecat, h.sexcat, h.iprcat) = (0, 0, 0, 0) and h.version <> 'Original'
left join {{ source('fact', 'jobs_and_wages') }} j
    on j.year = c.year and j.area_fips = c.geoid and j.own_code = '0' and j.industry_code = '10' and j.size_code = '0'
left join {{ source('fact', 'building_permit') }} b
    on b.level = 'county' and b.year = c.year and b.state_fips = c.state_fips and b.county_fips = c.county_fips
left join {{ source('fact', 'house_price_year') }} v on v.level = 'county' and v.area_code = c.geoid and v.year = c.year
left join {{ source('fact', 'county_income') }} i on i.state_fips = c.state_fips and i.county_fips = c.county_fips and i.year = c.year and i.agi_class = 0
-- BLS writes a county as CN, its code and zeros up to 15 characters; month 13 is the average of the year
left join {{ source('fact', 'local_unemployment') }} u
    on u.area_code = 'CN' || c.geoid || '00000000' and not u.seasonally_adjusted and u.year = c.year and u.month = 13
left join lateral (
    -- the row for all movers is 96 000 since 1996 and 00 001 before
    select sum(people) filter (where direction = 'in') as people_in, sum(people) filter (where direction = 'out') as people_out
    from {{ source('fact', 'county_migration') }} f
    where f.state_fips = c.state_fips and f.county_fips = c.county_fips and f.year = c.year
        and f.other_state_fips = case when c.year < 1996 then '00' else '96' end and f.other_county_fips = case when c.year < 1996 then '001' else '000' end
) m on true
