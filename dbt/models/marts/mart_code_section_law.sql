-- The laws that made or amended each section of the current U.S. Code, from the source credit printed under the section, with the bill where it is held.
-- Together with `mart_rule_legal_basis` it leads from a law to the rules that rest on the sections it wrote: join on `usc_identifier`. An authority line seldom names the law itself.
-- A credit lists every law that touched the section, however small the change.
--   role         wrote: the credit gives this law's own page for the section. parent_act: the section was added to this act by a later law ("Aug. 14, 1935, ch. 531, as added Pub. L. 108-173").
--   statute_page the first page of the Statutes at Large that the credit gives for this law; empty for a parent_act.
-- Since 1957 a credit names a law by number. Before, it gives date and chapter (`act_date`, `act_chapter`), which name one law of `core.law_document`; `file` and `document` lead to its text.
-- `public_law` of those laws: 1951-56 as published; 1908-1950 from the margin of the volume, only where the reading fits (`mart_law_margin_number`); earlier ones have none, nor have private laws.
-- An act that is not found, or fits two different laws, keeps its row with an empty `file`.
{{ config(materialized='table', indexes=[{'columns': ['usc_identifier']}, {'columns': ['public_law']}, {'columns': ['file', 'document']}]) }}

with reference as materialized (
    select s.identifier as usc_identifier, s.edition, u.credit_id, r.entry, r.target,
        replace(substring(r.target from '^/us/pl/(\d+/\d+)'), '/', '-') as cited_law,
        regexp_match(r.target, '^/us/act/(\d{4}-\d\d-\d\d)/ch(\d+\w?)(?:/|$)') as act,
        regexp_match(r.target, '^/us/stat/(\d+A?)/(\d+)') as stat
    from {{ source('core', 'us_code_section') }} s
    join {{ source('core', 'usc_unit') }} u on u.edition = s.edition and u.file = s.file and u.entry = s.entry
    join {{ source('core', 'usc_text_reference') }} r on r.text_id = u.credit_id
    where s.identifier is not null
), beside as (
    select *, lead(stat) over (partition by usc_identifier, edition, credit_id order by entry) as page from reference
), credited as materialized (
    select usc_identifier, edition, cited_law, act[1]::date as act_date, lower(act[2]) as act_chapter, (array_agg(page[1] || ' Stat. ' || page[2] order by entry) filter (where page is not null))[1] as statute_page
    from beside where cited_law is not null or act is not null
    group by 1, 2, 3, 4, 5
), old_law as materialized (
    -- the volumes print the chapter as the law's number until 1950, and under the number from 1951 to 1956; numbered resolutions have no chapter
    select d.file, d.document, d.document_date, d.title,
        lower(case when d.congress >= 82 then substring(p.body from '^\W*(?:Public|Private) Law \d+\s+chapter\s+(\d+\w?)\s') else substring(d.printed_number from '(\d+\w?)\W*$') end) as chapter,
        case when d.congress >= 82 and d.law_type = 'Public Law' then d.law_number else m.law_number end as public_law
    from {{ source('core', 'law_document') }} d
    left join {{ source('core', 'law_piece') }} p on p.file = d.file and p.document = d.document and p.piece = 1 and d.congress >= 82
    left join {{ ref('mart_law_margin_number') }} m on m.file = d.file and m.document = d.document and m.series = 'Public Law' and m.reading = 'fits'
    where d.document_date < '1957-02-01' and coalesce(d.law_type, '') !~ 'Resolution'
), by_chapter as materialized (
    -- a law that a volume prints twice is one law; two laws of one day with one chapter are not told apart
    select document_date, chapter, (array_agg(file order by file, document))[1] as file, (array_agg(document order by file, document))[1] as document, min(title) as title, min(public_law) as public_law
    from old_law where chapter is not null
    group by 1, 2 having count(distinct title) = 1
), found as (
    select c.*, coalesce(c.cited_law, o.public_law) as public_law, coalesce(l.title, o.title) as law_title, coalesce(l.document_date, o.document_date) as law_date,
        coalesce(l.file, o.file) as file, coalesce(l.document, o.document) as document
    from credited c
    left join {{ source('core', 'public_law') }} l on l.law_type = 'Public Law' and l.law_number = c.cited_law
    left join by_chapter o on o.document_date = c.act_date and o.chapter = c.act_chapter
)
select f.usc_identifier, f.edition, f.public_law, f.act_date, f.act_chapter, split_part(f.public_law, '-', 1)::int as congress, f.law_title, f.law_date, b.bill_id,
    case when f.statute_page is null then 'parent_act' else 'wrote' end as role, f.statute_page, f.file, f.document
from found f
left join (
    -- a law belongs to a bill of its own Congress; the publisher's files name a few laws of another
    select l.law_number, l.bill_id
    from {{ source('core', 'bill_law') }} l
    join {{ source('core', 'bill') }} k on k.bill_id = l.bill_id and k.legislative_session = split_part(l.law_number, '-', 1)
    where l.law_type = 'Public Law'
) b on b.law_number = f.public_law
