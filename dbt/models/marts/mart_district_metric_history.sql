-- Curated ACS metrics per congressional district for every loaded ACS 5-year release (2009 on).
-- Grain: release year x district geography x metric. Each release uses the districts and the boundary
-- the Census tabulated it for, so the same GEOID can be a different area after redistricting: compare
-- across years only within one boundary_vintage. Releases overlap; compare non-overlapping periods.
-- Margins use the Census rules in inventory/district-metrics.yaml and match district_metrics.evaluate().
-- A suppressed or absent component gives status 'missing' and a NULL value, never zero. The unemployment
-- table starts with the 2011 release and the education table with 2012; earlier years are 'missing'.
{{ config(materialized='table') }}

with components as (
    select * from (values
        -- BEGIN GENERATED COMPONENTS
        ('total_population', 'estimate', 'count', 'num', 'B01003_E001', 'B01003'),
        ('median_age', 'estimate', 'years', 'num', 'B01002_E001', 'B01002'),
        ('median_household_income', 'estimate', 'dollars', 'num', 'B19013_E001', 'B19013'),
        ('per_capita_income', 'estimate', 'dollars', 'num', 'B19301_E001', 'B19301'),
        ('population_under_18', 'estimate', 'count', 'num', 'B09001_E001', 'B09001'),
        ('population_65_plus', 'sum', 'count', 'num', 'B01001_E020', 'B01001'),
        ('population_65_plus', 'sum', 'count', 'num', 'B01001_E021', 'B01001'),
        ('population_65_plus', 'sum', 'count', 'num', 'B01001_E022', 'B01001'),
        ('population_65_plus', 'sum', 'count', 'num', 'B01001_E023', 'B01001'),
        ('population_65_plus', 'sum', 'count', 'num', 'B01001_E024', 'B01001'),
        ('population_65_plus', 'sum', 'count', 'num', 'B01001_E025', 'B01001'),
        ('population_65_plus', 'sum', 'count', 'num', 'B01001_E044', 'B01001'),
        ('population_65_plus', 'sum', 'count', 'num', 'B01001_E045', 'B01001'),
        ('population_65_plus', 'sum', 'count', 'num', 'B01001_E046', 'B01001'),
        ('population_65_plus', 'sum', 'count', 'num', 'B01001_E047', 'B01001'),
        ('population_65_plus', 'sum', 'count', 'num', 'B01001_E048', 'B01001'),
        ('population_65_plus', 'sum', 'count', 'num', 'B01001_E049', 'B01001'),
        ('age_65_plus_share', 'proportion', 'percent', 'num', 'B01001_E020', 'B01001'),
        ('age_65_plus_share', 'proportion', 'percent', 'num', 'B01001_E021', 'B01001'),
        ('age_65_plus_share', 'proportion', 'percent', 'num', 'B01001_E022', 'B01001'),
        ('age_65_plus_share', 'proportion', 'percent', 'num', 'B01001_E023', 'B01001'),
        ('age_65_plus_share', 'proportion', 'percent', 'num', 'B01001_E024', 'B01001'),
        ('age_65_plus_share', 'proportion', 'percent', 'num', 'B01001_E025', 'B01001'),
        ('age_65_plus_share', 'proportion', 'percent', 'num', 'B01001_E044', 'B01001'),
        ('age_65_plus_share', 'proportion', 'percent', 'num', 'B01001_E045', 'B01001'),
        ('age_65_plus_share', 'proportion', 'percent', 'num', 'B01001_E046', 'B01001'),
        ('age_65_plus_share', 'proportion', 'percent', 'num', 'B01001_E047', 'B01001'),
        ('age_65_plus_share', 'proportion', 'percent', 'num', 'B01001_E048', 'B01001'),
        ('age_65_plus_share', 'proportion', 'percent', 'num', 'B01001_E049', 'B01001'),
        ('age_65_plus_share', 'proportion', 'percent', 'den', 'B01001_E001', 'B01001'),
        ('poverty_rate', 'proportion', 'percent', 'num', 'B17001_E002', 'B17001'),
        ('poverty_rate', 'proportion', 'percent', 'den', 'B17001_E001', 'B17001'),
        ('bachelors_or_higher_rate', 'proportion', 'percent', 'num', 'B15003_E022', 'B15003'),
        ('bachelors_or_higher_rate', 'proportion', 'percent', 'num', 'B15003_E023', 'B15003'),
        ('bachelors_or_higher_rate', 'proportion', 'percent', 'num', 'B15003_E024', 'B15003'),
        ('bachelors_or_higher_rate', 'proportion', 'percent', 'num', 'B15003_E025', 'B15003'),
        ('bachelors_or_higher_rate', 'proportion', 'percent', 'den', 'B15003_E001', 'B15003'),
        ('unemployment_rate', 'proportion', 'percent', 'num', 'B23025_E005', 'B23025'),
        ('unemployment_rate', 'proportion', 'percent', 'den', 'B23025_E003', 'B23025'),
        ('foreign_born_share', 'proportion', 'percent', 'num', 'B05002_E013', 'B05002'),
        ('foreign_born_share', 'proportion', 'percent', 'den', 'B05002_E001', 'B05002'),
        ('hispanic_share', 'proportion', 'percent', 'num', 'B03003_E003', 'B03003'),
        ('hispanic_share', 'proportion', 'percent', 'den', 'B03003_E001', 'B03003')
        -- END GENERATED COMPONENTS
    ) as t(metric_id, kind, unit, role, field_id, table_id)
),
districts as (
    select distinct r.release_year, r.geography_id, g.geoid, r.boundary_id, b.boundary_vintage
    from {{ source('fact', 'acs_table_row') }} r
    join {{ source('core', 'geography') }} g on g.geography_id = r.geography_id
    left join {{ source('core', 'geography_boundary') }} b on b.boundary_id = r.boundary_id
    where g.geography_type = 'congressional_district' and r.table_id = 'B01003'  -- every release has it for every district
    union
    -- The 119th Congress map also has districts the 2024 release does not tabulate; keep them as 'missing'.
    select 2024, g.geography_id, g.geoid, b.boundary_id, b.boundary_vintage
    from {{ source('core', 'geography') }} g
    join {{ source('core', 'geography_boundary') }} b on b.geography_id = g.geography_id
    where g.geography_type = 'congressional_district' and b.boundary_vintage = 2024
),
ordinals as materialized (  -- where each field sits in its row's arrays, per release
    select distinct v.release_year, v.estimate_field_id, v.field_ordinal
    from {{ source('fact', 'acs_table_row_field') }} v
    where v.table_id in (select table_id from components)
      and v.estimate_field_id in (select field_id from components)
      and v.geography_id in (select geography_id from districts)
),
cells as (
    select
        d.release_year, d.geography_id, d.geoid, d.boundary_id, d.boundary_vintage,
        c.metric_id, c.kind, c.unit, c.role,
        r.estimates[o.field_ordinal] as estimate,
        r.margins_of_error[o.field_ordinal] as margin,
        r.source_artifact_id
    from districts d
    cross join components c
    left join ordinals o on o.release_year = d.release_year and o.estimate_field_id = c.field_id
    left join {{ source('fact', 'acs_table_row') }} r
      on r.release_year = d.release_year and r.geography_id = d.geography_id and r.table_id = c.table_id
),
joined as (
    select
        release_year, geography_id, geoid, boundary_id, boundary_vintage, metric_id, kind, unit,
        sum(estimate) filter (where role = 'num') as num,
        sqrt(sum(power(margin, 2)) filter (where role = 'num')) as num_moe,
        bool_or(estimate is null) filter (where role = 'num') as num_missing,
        bool_or(margin is null) filter (where role = 'num') as num_moe_null,
        sum(estimate) filter (where role = 'den') as den,
        sqrt(sum(power(margin, 2)) filter (where role = 'den')) as den_moe,
        coalesce(bool_or(estimate is null) filter (where role = 'den'), false) as den_missing,
        coalesce(bool_or(margin is null) filter (where role = 'den'), false) as den_moe_null,
        coalesce(array_agg(distinct source_artifact_id) filter (where source_artifact_id is not null), '{}'::uuid[]) as source_artifact_ids
    from cells
    group by 1, 2, 3, 4, 5, 6, 7, 8
),
valued as (
    select
        *,
        case
            when num_missing or den_missing then 'missing'
            when kind = 'proportion' and den = 0 then 'zero_denominator'
            else 'ok'
        end as status
    from joined
),
final as (
    select
        *,
        case when status <> 'ok' then null
             when kind = 'proportion' then num / den
             else num end as value
    from valued
)
select
    release_year,
    make_date(release_year - 4, 1, 1) as period_start,
    make_date(release_year, 12, 31) as period_end,
    geography_id,
    geoid as district_geoid,
    boundary_id,
    boundary_vintage,
    metric_id,
    unit,
    value,
    case
        when status <> 'ok' then null
        when kind <> 'proportion' then case when num_moe_null then null else num_moe end
        when num_moe_null or den_moe_null then null
        else sqrt(
            case when power(num_moe, 2) - power(value, 2) * power(den_moe, 2) >= 0
                 then power(num_moe, 2) - power(value, 2) * power(den_moe, 2)
                 else power(num_moe, 2) + power(value, 2) * power(den_moe, 2) end
        ) / den
    end as margin_of_error,
    status,
    source_artifact_ids,
    'established'::text as reliability_tier,
    '2026-12-18.1'::text as registry_version
from final
