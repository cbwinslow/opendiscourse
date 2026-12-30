-- For each rule and proposed rule of the Federal Register since 1994 and each part of the regulations it names: the edition whose authority lines say what law the part rests on.
--   basis  next_edition: the first edition revised after the document came out, which shows the part as a final rule left it (no more than two years later);
--          later_edition: that part has no authority line until a still later edition; earlier_edition: no later edition has one, as for the newest rules and for parts since removed;
--          none: no edition has an authority line for the part.
-- A proposed rule had not changed the part yet, and an authority line belongs to the whole part: it does not say which law one change rests on.
{{ config(materialized='table', indexes=[{'columns': ['publication_date', 'document_number']}, {'columns': ['cfr_title', 'cfr_part', 'edition']}]) }}

with editions as materialized (
    select distinct cfr_title, cfr_part, edition, revised_on from {{ ref('mart_regulation_authority') }} where cfr_part is not null
),
spans as materialized (
    -- an edition answers for documents from the day the one before it was revised until its own day
    select *, lag(revised_on) over part as previous, lead(revised_on) over part as following
    from editions window part as (partition by cfr_title, cfr_part order by revised_on)
),
named as materialized (
    select distinct d.publication_date, d.document_number, d.document_type, c.cfr_title, c.cfr_part
    from {{ source('core', 'federal_register_document') }} d
    join {{ source('core', 'federal_register_document_cfr') }} c using (publication_date, document_number)
    where d.document_type in ('Rule', 'Proposed Rule') and c.cfr_part is not null
)
select n.*, s.edition,
    case when s.edition is null then 'none' when s.revised_on <= n.publication_date then 'earlier_edition'
         when s.revised_on <= n.publication_date + interval '2 years' then 'next_edition' else 'later_edition' end as basis
from named n
left join spans s on s.cfr_title = n.cfr_title and s.cfr_part = n.cfr_part
    and ((s.revised_on > n.publication_date and (s.previous is null or s.previous <= n.publication_date))
         or (s.following is null and s.revised_on <= n.publication_date))
