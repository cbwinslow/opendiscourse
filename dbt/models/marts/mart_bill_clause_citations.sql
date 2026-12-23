-- Deterministic statutory citations and dollar appropriations extracted from GovInfo BILLS
-- clause chunks (Phase 8D). Materialized table over mart.mart_bill_clauses (indexed for
-- sub-second bill dossier lookups in Phase 10A) extracting:
--   1. U.S. Code citations (citation_type = 'usc')
--   2. Public Law citations (citation_type = 'public_law')
--   3. Explicit dollar amounts (citation_type = 'dollar_amount', normalized to amount_usd)
-- Zero name-matching, zero verdict labels, explicit reliability_tier='established'.
{{ config(
    materialized='table',
    post_hook=[
        "CREATE INDEX IF NOT EXISTS mart_bill_clause_citations_bill_idx ON {{ this }} (congress, lower(bill_type), bill_number)",
        "CREATE INDEX IF NOT EXISTS mart_bill_clause_citations_type_norm_idx ON {{ this }} (citation_type, normalized_citation)",
    ]
) }}

with usc as (
    select
        c.chunk_id,
        c.document_id,
        c.congress,
        c.bill_type,
        c.bill_number,
        c.version_code,
        c.section_number,
        'usc'::text as citation_type,
        trim(m[0]) as raw_citation,
        m[1] || ' U.S.C. ' || m[2] as normalized_citation,
        null::numeric as amount_usd,
        c.canonical_url,
        c.source_artifact_id
    from {{ ref('mart_bill_clauses') }} c
    cross join lateral regexp_matches(
        c.clause_text,
        '\m(\d{1,2})\s+U\.?\s*S\.?\s*C\.?\s*(?:§+\s*|sec(?:tion)?\.?\s*)?(\d+[a-zA-Z0-9\-]*(?:\([a-zA-Z0-9]+\))*)',
        'gi'
    ) as m
),
publaw as (
    select
        c.chunk_id,
        c.document_id,
        c.congress,
        c.bill_type,
        c.bill_number,
        c.version_code,
        c.section_number,
        'public_law'::text as citation_type,
        trim(m[0]) as raw_citation,
        'Pub. L. ' || m[1] || '-' || m[2] as normalized_citation,
        null::numeric as amount_usd,
        c.canonical_url,
        c.source_artifact_id
    from {{ ref('mart_bill_clauses') }} c
    cross join lateral regexp_matches(
        c.clause_text,
        '\mPub(?:lic)?\.?\s*L(?:aw)?\.?\s*(?:No\.?\s*)?(\d{1,3})[-–](\d{1,4})\M',
        'gi'
    ) as m
),
dollars as (
    select
        c.chunk_id,
        c.document_id,
        c.congress,
        c.bill_type,
        c.bill_number,
        c.version_code,
        c.section_number,
        'dollar_amount'::text as citation_type,
        trim(m[0]) as raw_citation,
        '$' || m[1] || coalesce(' ' || lower(m[2]), '') as normalized_citation,
        (
            replace(m[1], ',', '')::numeric
            * case lower(coalesce(m[2], ''))
                when 'trillion' then 1000000000000::numeric
                when 'billion' then 1000000000::numeric
                when 'million' then 1000000::numeric
                when 'thousand' then 1000::numeric
                else 1::numeric
              end
        ) as amount_usd,
        c.canonical_url,
        c.source_artifact_id
    from {{ ref('mart_bill_clauses') }} c
    cross join lateral regexp_matches(
        c.clause_text,
        '\$\s*([\d,]+(?:\.\d+)?)(?:\s+(trillion|billion|million|thousand))?\M',
        'gi'
    ) as m
    where replace(m[1], ',', '') ~ '^[0-9]+(\.[0-9]+)?$'
),
combined as (
    select * from usc
    union all
    select * from publaw
    union all
    select * from dollars
)
select
    chunk_id,
    document_id,
    congress,
    bill_type,
    bill_number,
    version_code,
    section_number,
    citation_type,
    raw_citation,
    normalized_citation,
    amount_usd,
    canonical_url,
    source_artifact_id,
    'established'::text as reliability_tier,
    'v1'::text as metric_version
from combined
