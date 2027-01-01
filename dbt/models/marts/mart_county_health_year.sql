-- County health estimates from CDC PLACES (2025 release), one row per county x data year x measure x value type.
-- Crude prevalence (CrdPrv) and age-adjusted prevalence (AgeAdjPrv) are separate rows: never add them or treat them
-- as one series. The 2022 and 2023 data years carry different measure sets; a measure missing for a county-year is
-- absent, not zero. The publisher's US aggregate (location_id '59') is excluded here and remains in
-- fact.cdc_places_estimate. A NULL data_value means the publisher withheld the estimate (with footnote).
{{ config(materialized='table') }}

with estimates as (
    select
        release_year,
        location_id as county_geoid,
        data_year,
        measure_id,
        data_value_type_id,
        data_value,
        low_confidence_limit,
        high_confidence_limit,
        total_population,
        total_pop_18_plus,
        footnote_symbol,
        footnote,
        state_abbr,
        state_desc,
        location_name as county_name
    from {{ source('fact', 'cdc_places_estimate') }}
    where release_year = 2025
      and geography_level = 'county'
      and location_id ~ '^[0-9]{5}$'
      and location_id <> '59'
),
measures as (
    select
        measure_id,
        data_value_type_id,
        category_id,
        category,
        measure,
        data_value_unit,
        data_value_type,
        short_question_text,
        datasource
    from {{ source('fact', 'cdc_places_measure') }}
)
select
    e.release_year,
    e.data_year,
    e.county_geoid,
    left(e.county_geoid, 2) as state_fips,
    right(e.county_geoid, 3) as county_fips,
    e.state_abbr,
    e.state_desc,
    e.county_name,
    e.measure_id,
    m.category_id,
    m.category,
    m.measure,
    m.short_question_text,
    e.data_value_type_id,
    m.data_value_type,
    m.data_value_unit,
    e.data_value,
    e.low_confidence_limit,
    e.high_confidence_limit,
    e.total_population,
    e.total_pop_18_plus,
    e.footnote_symbol,
    e.footnote,
    m.datasource,
    e.county_geoid || '|' || e.data_year || '|' || e.measure_id || '|' || e.data_value_type_id as county_measure_key,
    'CrdPrv is crude prevalence and AgeAdjPrv is age-adjusted prevalence; never add them. Data years 2022 and 2023 have different measure sets, so an absent measure is not zero. The US aggregate row (location_id 59) is excluded.'::text as caveat
from estimates e
left join measures m
    on m.measure_id = e.measure_id
    and m.data_value_type_id = e.data_value_type_id
