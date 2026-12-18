-- One row per CourtListener opinion cluster (Phase 8C-3). Context-only: judge and panel
-- names are the raw strings CourtListener supplies and are never matched to people;
-- citations are kept as printed and are not resolved to statutes or bills. Every row
-- links to the retained JSON artifact and the public CourtListener page.
{{ config(materialized='view') }}

select
    d.document_id,
    (d.metadata->>'cluster_id')::bigint as cluster_id,
    (d.metadata->>'docket_id')::bigint as docket_id,
    d.metadata->>'court_id' as court_id,
    d.metadata->>'court' as court_name,
    d.title as case_name,
    d.metadata->>'docket_number' as docket_number,
    d.published_at::date as date_filed,
    d.metadata->>'status' as publication_status,
    d.metadata->'citations' as citations,
    (d.metadata->>'cite_count')::int as cite_count,
    d.metadata->>'judge_raw' as judge_raw,
    d.metadata->'panel_names_raw' as panel_names_raw,
    d.metadata->'opinions' as opinions,
    d.canonical_url,
    d.artifact_id as source_artifact_id,
    'context_only'::text as join_status,
    'established'::text as reliability_tier,
    'courtlistener-clusters-v1'::text as metric_version
from {{ source('core', 'document') }} d
where d.document_type = 'courtlistener_opinion_cluster'
