-- Read-only clause search surface over core.document_chunk (Phase 8B). One row per
-- deterministic clause chunk of a GovInfo BILLS XML version (113th Congress on), or one
-- 350-word window of the plain text for 1993-2012, where no XML structure exists, with the bill identity,
-- structural path, and the retained source artifact, so a search hit can be traced to
-- its XML element. Query with full-text or ILIKE on clause_text; no entity tags or
-- verdict labels here (tags, if ever added, are a separate exploratory layer).
{{ config(materialized='view') }}

select
    c.chunk_id,
    c.document_id,
    c.ordinal,
    d.congress,
    d.bill_type,
    d.bill_number,
    d.version_code,
    c.metadata->>'bill_stage' as bill_stage,
    c.metadata->>'section_number' as section_number,
    c.metadata->>'heading' as heading,
    c.metadata->'path' as structural_path,
    c.metadata->>'xml_id' as xml_id,
    c.metadata->>'xml_xpath' as xml_xpath,
    c.token_count,
    c.text as clause_text,
    d.canonical_url,
    d.artifact_id as source_artifact_id,
    d.source_member,
    'established'::text as reliability_tier,
    coalesce(c.metadata->>'chunker_version', 'text-window-v1') as metric_version
from {{ source('core', 'document_chunk') }} c
join {{ source('core', 'document') }} d on d.document_id = c.document_id
where d.document_type in ('govinfo_bill_text', 'govinfo_bill_html')
