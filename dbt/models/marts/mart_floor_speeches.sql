-- One row per (Congressional Record granule, speaker) (Phase 8C). A granule is a speech,
-- section of proceedings, extension of remarks, or Daily Digest part, with the page
-- citation and primary-source URLs. person_id is resolved only through the official
-- BioGuide id GPO prints in the record (core.person_identifier, namespace 'bioguide');
-- unresolved ids stay as rows with a null person_id. Names are never matched, and no
-- row carries a score or verdict label.
{{ config(materialized='view') }}

select
    d.document_id,
    d.source_key as granule_id,
    d.metadata->>'issue' as issue_id,
    d.title,
    d.published_at,
    d.metadata->>'granule_class' as granule_class,
    d.metadata->>'chamber' as chamber,
    d.metadata->>'citation' as citation,
    d.metadata->>'page_start' as page_start,
    d.metadata->>'page_end' as page_end,
    s->>'bioguide_id' as bioguide_id,
    s->>'role' as speaker_role,
    s->>'party' as party,
    s->>'state' as state,
    pi.person_id,
    case when pi.person_id is null then 'unresolved_bioguide_id' else 'resolved_by_bioguide' end
        as person_join_status,
    d.canonical_url,
    d.metadata->>'html_url' as html_url,
    d.metadata->>'pdf_url' as pdf_url,
    d.artifact_id as source_artifact_id,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from {{ source('core', 'document') }} d
cross join lateral jsonb_array_elements(coalesce(d.metadata->'speakers', '[]'::jsonb)) as s
left join {{ source('core', 'person_identifier') }} pi
  on pi.namespace = 'bioguide' and pi.external_id = s->>'bioguide_id'
where d.document_type = 'govinfo_crec_granule'
