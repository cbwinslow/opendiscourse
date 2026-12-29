-- What each agency published in the Federal Register each year since 1994: rules, proposed rules, notices, and pages.
-- A document that names several agencies counts once for each, and most name a department and its bureau: never add agencies together. The row with scope 'all' counts each document once.
-- `significant` is the government's own mark, given to few documents and only where the publisher holds it: `significance_known` says for how many rules it is known.
-- Counts say how much an agency published, not how much a rule matters. In 1994 nearly every document has no type (see `type_unknown`), so its rules cannot be counted.
{{ config(materialized='table', indexes=[{'columns': ['agency_id', 'year']}, {'columns': ['year', 'scope']}]) }}

with documents as materialized (
    select publication_date, document_number, extract(year from publication_date)::int as year, document_type, significant,
        -- one document of 1994 ends before it starts, as printed
        case when page_length > 0 then page_length end as pages
    from {{ source('core', 'federal_register_document') }}
),
named as (
    select distinct publication_date, document_number, agency_id
    from {{ source('core', 'federal_register_document_agency') }}
    where agency_id is not null
),
counted as (
    select a.agency_id, d.year, d.document_type, d.significant, d.pages
    from named a join documents d using (publication_date, document_number)
    union all
    select null, year, document_type, significant, pages from documents
),
totals as (
    select agency_id, year,
        count(*) as documents,
        count(*) filter (where document_type = 'Rule') as rules,
        count(*) filter (where document_type = 'Proposed Rule') as proposed_rules,
        count(*) filter (where document_type = 'Notice') as notices,
        count(*) filter (where document_type = 'Presidential Document') as presidential_documents,
        count(*) filter (where document_type is null or document_type = 'Uncategorized Document') as type_unknown,
        count(*) filter (where document_type = 'Rule' and significant) as significant_rules,
        count(*) filter (where document_type = 'Rule' and significant is not null) as significance_known,
        sum(pages) as pages,
        sum(pages) filter (where document_type = 'Rule') as rule_pages
    from counted group by 1, 2
)
select
    case when t.agency_id is null then 'all' else 'agency' end as scope,
    t.agency_id, g.name as agency, g.short_name, g.parent_id as parent_agency_id, p.name as parent_agency,
    t.year, t.documents, t.rules, t.proposed_rules, t.notices, t.presidential_documents, t.type_unknown,
    t.significant_rules, t.significance_known, t.pages, t.rule_pages,
    -- the year still running is not comparable with a full one
    t.year = extract(year from (select max(publication_date) from documents))::int as is_latest_year,
    'established'::text as reliability_tier, 'v1'::text as metric_version
from totals t
left join {{ source('core', 'federal_register_agency') }} g on g.agency_id = t.agency_id
left join {{ source('core', 'federal_register_agency') }} p on p.agency_id = g.parent_id
