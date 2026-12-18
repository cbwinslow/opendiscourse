-- One row per (hearing, roster member) from GovInfo committee hearing MODS (Phase 8C).
-- A roster entry means the member is listed on the hearing record by GPO; it is not
-- proof of attendance. person_id is resolved only through the official BioGuide id in
-- core.person_identifier; unresolved ids stay as rows with a null person_id. Witnesses
-- are raw strings and never matched to people.
{{ config(materialized='view') }}

select
    d.document_id,
    d.source_key as package_id,
    d.title as hearing_title,
    d.congress,
    d.metadata->>'chamber' as chamber,
    coalesce(d.metadata->>'held_date', d.metadata->>'date_issued') as hearing_date,
    d.published_at,
    d.metadata->'committees'->0->>'authority_id' as committee_authority_id,
    d.metadata->'committees'->0->>'name' as committee_name,
    m->>'bioguide_id' as bioguide_id,
    m->>'role' as roster_role,
    m->>'party' as party,
    m->>'state' as state,
    pi.person_id,
    case when pi.person_id is null then 'unresolved_bioguide_id' else 'resolved_by_bioguide' end
        as person_join_status,
    d.canonical_url,
    d.artifact_id as source_artifact_id,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from {{ source('core', 'document') }} d
cross join lateral jsonb_array_elements(coalesce(d.metadata->'roster_members', '[]'::jsonb)) as m
left join {{ source('core', 'person_identifier') }} pi
  on pi.namespace = 'bioguide' and pi.external_id = m->>'bioguide_id'
where d.document_type = 'govinfo_hearing'
