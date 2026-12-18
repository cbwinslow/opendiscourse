-- Curated ACS metrics per congressional district (Story 10.5 registry, Story 10.6).
-- Grain: district geography x metric, for the 2024 ACS 5-year release on the 2024 TIGER
-- (119th Congress) boundary. Values are descriptive; margins use the Census rules in
-- inventory/district-metrics.yaml and match district_metrics.evaluate(). A suppressed or
-- absent component gives status 'missing' and a NULL value, never zero.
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
metrics as (
    select distinct metric_id, kind, unit from components
),
expected as (
    select metric_id, role, count(*) as expected_fields from components group by 1, 2
),
districts as (
    select g.geography_id, g.geoid, b.boundary_id, b.boundary_vintage
    from {{ source('core', 'geography') }} g
    join {{ source('core', 'geography_boundary') }} b on b.geography_id = g.geography_id
    where g.geography_type = 'congressional_district' and b.boundary_vintage = 2024
),
parts as (
    select
        d.geography_id,
        c.metric_id,
        c.role,
        count(*) as fields_found,
        bool_or(v.estimate is null) as any_estimate_null,
        bool_or(v.margin_of_error is null) as any_margin_null,
        sum(v.estimate) as estimate,
        sqrt(sum(power(v.margin_of_error, 2))) as margin,
        array_agg(distinct v.source_artifact_id) as source_artifact_ids
    from districts d
    join components c on true
    join {{ source('fact', 'acs_table_row_field') }} v
      on v.geography_id = d.geography_id
     and v.release_year = 2024
     and v.estimate_field_id = c.field_id
    group by 1, 2, 3
),
joined as (
    select
        d.geography_id, d.geoid, d.boundary_id, d.boundary_vintage,
        m.metric_id, m.kind, m.unit,
        n.estimate as num, n.margin as num_moe,
        (n.fields_found is null or n.fields_found < en.expected_fields or n.any_estimate_null) as num_missing,
        (n.fields_found is not null and n.any_margin_null) as num_moe_null,
        dn.estimate as den, dn.margin as den_moe,
        case when m.kind = 'proportion'
             then (dn.fields_found is null or dn.fields_found < ed.expected_fields or dn.any_estimate_null)
             else false end as den_missing,
        (dn.fields_found is not null and dn.any_margin_null) as den_moe_null,
        coalesce(n.source_artifact_ids, '{}'::uuid[]) || coalesce(dn.source_artifact_ids, '{}'::uuid[]) as source_artifact_ids
    from districts d
    cross join metrics m
    join expected en on en.metric_id = m.metric_id and en.role = 'num'
    left join expected ed on ed.metric_id = m.metric_id and ed.role = 'den'
    left join parts n on n.geography_id = d.geography_id and n.metric_id = m.metric_id and n.role = 'num'
    left join parts dn on dn.geography_id = d.geography_id and dn.metric_id = m.metric_id and dn.role = 'den'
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
