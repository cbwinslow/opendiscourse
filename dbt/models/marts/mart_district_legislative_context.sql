-- Cross-domain district-linked housing & demographic context (Phase 5D).
-- Bridges legislative districts (congressional_district, sldu, sldl) via
-- core.geography_crosswalk to county-level Census ACS measurements in
-- mart.mart_geography_year_measurement.
-- Uses explicit crosswalk weights when present (reliability_tier='estimated')
-- and falls back to equal-weight overlap averages when Census relationship
-- files carry weight_type='none' (reliability_tier='exploratory').
{{ config(materialized='table') }}

with district_county_values as (
    select
        g_dist.geography_id as district_geography_id,
        g_dist.geography_type as district_type,
        g_dist.geoid as district_geoid,
        g_dist.name as district_name,
        g_dist.state_fips,
        cw.weight_type,
        m.dataset_id,
        m.field_id,
        m.period_year,
        m.unit,
        coalesce(cw.weight, 1.0) as effective_weight,
        (cw.weight is not null and cw.weight > 0) as has_explicit_weight,
        m.value_numeric_avg
    from {{ source('core', 'geography_crosswalk') }} cw
    join {{ source('core', 'geography') }} g_dist
      on g_dist.geography_id = cw.from_geography_id
     and g_dist.geography_type in ('congressional_district', 'sldu', 'sldl')
    join {{ ref('mart_geography_year_measurement') }} m
      on m.geography_id = cw.to_geography_id
    where m.value_numeric_avg is not null
)
select
    district_geography_id,
    district_type,
    district_geoid,
    district_name,
    state_fips,
    weight_type,
    dataset_id,
    field_id,
    period_year,
    unit,
    round(
        (sum(value_numeric_avg * effective_weight) / nullif(sum(effective_weight), 0))::numeric,
        4
    ) as weighted_value_avg,
    round(sum(effective_weight)::numeric, 4) as crosswalk_weight_sum,
    count(*) as contributing_geographies,
    case
        when bool_and(has_explicit_weight) then 'estimated'::text
        else 'exploratory'::text
    end as reliability_tier,
    'v1'::text as metric_version
from district_county_values
group by
    district_geography_id,
    district_type,
    district_geoid,
    district_name,
    state_fips,
    weight_type,
    dataset_id,
    field_id,
    period_year,
    unit
