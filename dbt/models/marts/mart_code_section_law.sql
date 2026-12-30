-- The public laws that made or amended each section of the current U.S. Code, from the source credit printed under the section, with the bill where it is held.
-- Together with `mart_rule_legal_basis` it leads from a law to the rules that rest on the sections it wrote: join on `usc_identifier`. An authority line seldom names the law itself.
-- A credit lists every law that touched the section, however small the change. Laws before 1957 are credited by date and chapter, without a number, and are not here.
{{ config(materialized='table', indexes=[{'columns': ['usc_identifier']}, {'columns': ['public_law']}]) }}

with credited as materialized (
    select distinct s.identifier as usc_identifier, s.edition, replace(substring(r.target from '^/us/pl/(\d+/\d+)'), '/', '-') as public_law
    from {{ source('core', 'us_code_section') }} s
    join {{ source('core', 'usc_unit') }} u on u.edition = s.edition and u.file = s.file and u.entry = s.entry
    join {{ source('core', 'usc_text_reference') }} r on r.text_id = u.credit_id
    where s.identifier is not null and r.target ~ '^/us/pl/\d+/\d+'
)
select c.usc_identifier, c.edition, c.public_law, split_part(c.public_law, '-', 1)::int as congress, l.title as law_title, l.document_date as law_date, b.bill_id
from credited c
left join {{ source('core', 'public_law') }} l on l.law_type = 'Public Law' and l.law_number = c.public_law
left join (
    -- a law belongs to a bill of its own Congress; the publisher's files name a few laws of another
    select l.law_number, l.bill_id
    from {{ source('core', 'bill_law') }} l
    join {{ source('core', 'bill') }} k on k.bill_id = l.bill_id and k.legislative_session = split_part(l.law_number, '-', 1)
    where l.law_type = 'Public Law'
) b on b.law_number = c.public_law
