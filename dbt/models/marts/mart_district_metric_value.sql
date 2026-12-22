-- Curated ACS metrics per congressional district (Story 10.5 registry, Story 10.6).
-- Grain: district geography x metric. This is the 2024 release on the 119th Congress boundary, taken from
-- mart_district_metric_history, which holds the calculation and every other release.
{{ config(materialized='table') }}

select
    geography_id, district_geoid, boundary_id, boundary_vintage, metric_id, unit, value,
    margin_of_error, status, source_artifact_ids, reliability_tier, registry_version
from {{ ref('mart_district_metric_history') }}
where release_year = 2024 and boundary_vintage = 2024
