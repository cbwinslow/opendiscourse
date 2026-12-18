-- One row per political division x boundary vintage x observation period (Story 10.6).
-- First release: the 119th Congress boundary (TIGER 2024) with the 2020-2024 ACS 5-year
-- window. Deliberately not a "district year": the ACS value is a pooled five-year window.
-- Descriptive context only; constituency outcomes here are not causal attribution to a member.
-- CVAP (Story 10.7) is the Census special tabulation: an estimate with a margin, not a registered-voter count.
-- Drill-through: source_artifact_ids -> ingest.artifact; fact.acs_table_row_field by geography_id.
{{ config(materialized='table') }}

with links as (
    select
        db.division_id, db.boundary_id, db.congress,
        db.valid_from as boundary_valid_from, db.valid_to as boundary_valid_to,
        d.ocd_division_id, d.label as division_label,
        g.geography_id, g.geoid as district_geoid, b.boundary_vintage
    from {{ source('core', 'division_boundary') }} db
    join {{ source('core', 'division') }} d on d.division_id = db.division_id
    join {{ source('core', 'geography_boundary') }} b on b.boundary_id = db.boundary_id
    join {{ source('core', 'geography') }} g on g.geography_id = b.geography_id
    where g.geography_type = 'congressional_district' and db.congress = 119
),
metrics as (
    select
        boundary_id,
        count(*) as metrics_total,
        count(*) filter (where status = 'ok') as metrics_ok,
        jsonb_object_agg(
            metric_id,
            jsonb_build_object('value', value, 'margin_of_error', margin_of_error, 'status', status, 'unit', unit)
        ) as metrics,
        array_agg(distinct a) filter (where a is not null) as source_artifact_ids
    from {{ ref('mart_district_metric_value') }}
    left join lateral unnest(source_artifact_ids) as a on true
    group by boundary_id
),
cvap as (
    select
        boundary_id,
        max(voting_age_estimate) filter (where line_number = 1) as voting_age_estimate,
        max(voting_age_moe) filter (where line_number = 1) as voting_age_moe,
        max(cvap_estimate) filter (where line_number = 1) as cvap_estimate,
        max(cvap_moe) filter (where line_number = 1) as cvap_moe,
        jsonb_object_agg(
            line_title,
            jsonb_build_object('cvap', cvap_estimate, 'cvap_moe', cvap_moe, 'voting_age', voting_age_estimate, 'voting_age_moe', voting_age_moe)
        ) as cvap_by_line,
        max(source_artifact_id::text)::uuid as cvap_source_artifact_id
    from {{ source('fact', 'cvap_estimate') }}
    where release_year = 2024
    group by boundary_id
)
select
    l.division_id,
    l.boundary_id,
    l.geography_id,
    l.ocd_division_id,
    l.division_label,
    l.district_geoid,
    l.boundary_vintage,
    l.congress,
    l.boundary_valid_from,
    l.boundary_valid_to,
    2024::int as release_year,
    date '2020-01-01' as period_start,
    date '2024-12-31' as period_end,
    5::int as survey_window_years,
    coalesce(m.metrics_total, 0) as metrics_total,
    coalesce(m.metrics_ok, 0) as metrics_ok,
    case
        when coalesce(m.metrics_ok, 0) = 0 then 'none'
        when m.metrics_ok = m.metrics_total then 'complete'
        else 'partial'
    end as coverage_status,
    coalesce(m.metrics, '{}'::jsonb) as metrics,
    c.voting_age_estimate,
    c.voting_age_moe,
    c.cvap_estimate,
    c.cvap_moe,
    case when c.voting_age_estimate > 0 then c.cvap_estimate / c.voting_age_estimate end as cvap_share_of_voting_age,
    case when c.voting_age_estimate > 0 and c.cvap_moe is not null and c.voting_age_moe is not null then
        sqrt(
            case when power(c.cvap_moe, 2) - power(c.cvap_estimate / c.voting_age_estimate, 2) * power(c.voting_age_moe, 2) >= 0
                 then power(c.cvap_moe, 2) - power(c.cvap_estimate / c.voting_age_estimate, 2) * power(c.voting_age_moe, 2)
                 else power(c.cvap_moe, 2) + power(c.cvap_estimate / c.voting_age_estimate, 2) * power(c.voting_age_moe, 2) end
        ) / c.voting_age_estimate
    end as cvap_share_moe,
    coalesce(c.cvap_by_line, '{}'::jsonb) as cvap_by_line,
    c.cvap_source_artifact_id,
    coalesce(m.source_artifact_ids, '{}'::uuid[]) as source_artifact_ids,
    'established'::text as reliability_tier,
    '2026-12-18.1'::text as registry_version,
    'Descriptive context for the district population; not a measure of, or attribution to, any member.'::text as caveat
from links l
left join metrics m on m.boundary_id = l.boundary_id
left join cvap c on c.boundary_id = l.boundary_id
