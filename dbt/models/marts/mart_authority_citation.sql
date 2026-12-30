-- Every law, section of the U.S. Code and executive order that an authority line of the Code of Federal Regulations cites, taken apart.
-- An authority line is the note in which a regulation names the law that allows it. `authority_id` is the md5 of the printed line; the same line stands in many editions and is read once.
-- Nothing is guessed. A section counts as found only if some edition of the Code since 1994, or the current one, has it; otherwise `status` says so and the printed words stay.
--   form   single; range (one row for each section between the two printed ends, in the Code's own order); act ("et seq.": the section and what follows it, not expanded); note.
--   usc_identifier is the section's address in the Code, today or when it last stood there; empty for a block that the Code lists as one line, such as "7213 to 7217", all repealed.
--   status found; not_found; range_not_resolved (an end is unknown: one row, not expanded); not_checked (appendices and chapters).
-- Reading a list stops at the first words that are not a citation, so a citation after them without its own title number is left out. "7 CFR 2.7" and "59 FR 29525" are not laws and are left out.
{{ config(materialized='table', indexes=[{'columns': ['authority_id']}, {'columns': ['usc_identifier']}, {'columns': ['public_law']}, {'columns': ['executive_order']}]) }}

with editions as materialized (
    -- the current Code first, then the newest year
    select edition, case when kind = 'release' then 9999 else edition::int end as rank
    from {{ source('core', 'usc_edition') }} e
    where kind <> 'release' or edition = (select edition from {{ source('core', 'us_code_section') }} limit 1)
),
code as materialized (
    select u.title, n.number, u.identifier, e.rank, u.edition, u.file, u.entry
    from {{ source('core', 'usc_unit') }} u
    join editions e using (edition)
    cross join lateral regexp_split_to_table(u.number, '\s*,\s*') n(number)
    where u.kind = 'section' and u.number is not null
),
chapter_numbers as materialized (
    select distinct u.title, u.number from {{ source('core', 'usc_unit') }} u where u.kind = 'chapter' and u.number is not null
),
known as materialized (
    select title, number, max(identifier) as identifier, bool_or(rank = 9999) as in_current_code,
        min(rank) filter (where rank < 9999) as first_code_year, max(rank) filter (where rank < 9999) as last_code_year
    from code group by 1, 2
),
lines as materialized (
    select md5(authority) as authority_id,
        regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(regexp_replace(
            translate(authority, U&'\2013\2014\2011\2212', '----'),
            '\m[Cc]hs\.?\s*(?=\d)', 'chapters ', 'g'),
            '\m[Cc]h\.\s*(?=\d)', 'chapter ', 'g'),
            '\m(\d+)\s+App\.?\s+U\.?\s*S\.?\s*C\.?', '\1 U.S.C. App. ', 'gi'),
            '\mU\.?\s*S\.?\s*C\.?(\s*A\.)?(?=[^a-z])(\s*([Ss]ecs?\.|[Ss]ections?\M|§+))?', 'U.S.C. ', 'g'),
            '\s*(-|\mthrough\M|\mthru\M|(?<=[0-9a-z)])\s+to\s+(?=\d))\s*', '-', 'g'),
            ',?\s*\(?\mnotes?\M\)?', ' note', 'g'),
            ',?\s*\met\.?\s*seq\M\.?', ' et seq', 'gi'),
            '(\d[a-z0-9-]*)\s+(\([a-zA-Z0-9]{1,5}\))', '\1\2', 'g'),
            '\m(\d+)\s([a-z])(?=[-,;.(]|$)', '\1\2', 'g'),
            '\s+', ' ', 'g') as line
    from (select distinct authority from {{ source('core', 'cfr_unit') }} where authority is not null) a
),
-- cut the line in front of everything that starts a new kind of citation, so that a title number never carries over to a page of the Federal Register
segments as materialized (
    select l.authority_id, s.position, s.words,
        case when s.words ~ '^\d+[A-Z]?\s*U\.S\.C\.' then 'usc' when s.words ~* '^(Pub|P\.)' then 'law' else 'order' end as head,
        substring(s.words from '^(\d+[A-Z]?)\s*U\.S\.C\.') as usc_title
    from lines l
    cross join lateral regexp_split_to_table(regexp_replace(l.line,
        '(\m\d+[A-Z]?\s*U\.S\.C\.|\m\d+\s*(?:CFR|C\.F\.R|FR|F\.R|Stat|Fed\.|Comp)\M|\mPub\.?\s*L\M|\mPublic Laws?\M|\mP\.\s?L\.|\mE\.\s?O\M|\mExecutive Orders?\M|\mExec\. Orders?\M|\m[Ss]ecs?\M|\m[Ss]ections?\M|§|\m[Tt]itles?\M|\m[Ss]ubparts?\M|\m[Pp]arts?\M|\m[Aa]rticles?\M)',
        chr(1) || '\1', 'g'), chr(1)) with ordinality s(words, position)
    where s.words ~* '^(\d+[A-Z]?\s*U\.S\.C\.|Pub\.?\s*L|Public Law|P\.\s?L|E\.\s?O|Exec)'
),
tokens as materialized (
    select authority_id, position, head, usc_title, t.place,
        btrim(regexp_replace(btrim(t.token), '^(and|or|&)\s+', ''), ' .:-') as token
    from segments
    cross join lateral regexp_replace(words, '^(\d+[A-Z]?\s*U\.S\.C\.|Pub\.?\s*L\M|Public Laws?|P\.\s?L|E\.\s?O|Executive Orders?|Exec\. Orders?)[\s.,]*(Nos?\M\.?\s*)?', '', 'i') b(body)
    -- (b)(2) belongs to the section before it; an opened bracket ends with the segment; a closed one ends a list
    cross join lateral regexp_split_to_table(regexp_replace(regexp_replace(regexp_replace(regexp_replace(b.body, '\([^()]*\)', '', 'g'), '\([^()]*$', ''), '[)\]]', ',', 'g'),
        -- "552 as amended": the number counts, the words after it end the list
        '(\d[0-9a-z-]*)\s+(as|unless|which|is|are|was|were|added|issued|for|where|in|of|at|by)\M', '\1, \2', 'g'),
        '\s*[,;:]\s*|\s+(?:and|or|&)\s+|\.\s+(?=[A-Z0-9])') with ordinality t(token, place)
),
read as materialized (
    select *, bool_and(fits) over list as reached, bool_or(token ~* '^app') over list as appendix, bool_or(token ~* '^(chapters|chs)') over list as chapters,
        bool_or(token ~* '^ch') over list as after_chapter
    from (
        select *, case head
            when 'usc' then token ~* '^(app(endix)?\.?\s*)?((chapters?|chs?\.)\s*)?\d+[a-z]*(-[0-9a-z]+)*( et seq| note)*$' or token ~* '^app(endix)?$'
            when 'law' then token ~ '^\d+-\d+( note)?$' else token ~ '^\d{4,5}$' end as fits
        from tokens where token not in ('', 'and', 'or', '&')
    ) t
    window list as (partition by authority_id, position order by place)
),
-- "chapters 35, 36" are chapters. After one "chapter" or "ch." a number can be either: it is a chapter if the title has a chapter with it ("ch. 106, 107, 1606"), else a section ("chapter 43 and 5307").
cited as materialized (
    select authority_id, position, place, head, usc_title, token as printed, appendix,
        chapters or token ~* '\mch(apter|\.)' or (after_chapter and exists (select 1 from chapter_numbers n where n.title = usc_title and n.number = regexp_replace(token, '( et seq| note)+$', '', 'i'))) as chapter, token ~ 'note' as note, token ~ 'et seq' as act,
        regexp_replace(regexp_replace(token, '( et seq| note)+$', '', 'i'), '^(app(endix)?\.?\s*)?((chapters?|chs?\.)\s*)?', '', 'i') as number
    from read where reached and token !~* '^app(endix)?$'
),
sections as materialized (
    select c.*, k.number is not null as found, k.identifier, k.in_current_code, k.first_code_year, k.last_code_year
    from cited c left join known k on k.title = c.usc_title and k.number = c.number
    where c.head = 'usc' and not c.appendix and not c.chapter
),
-- "601-602" is a range and "371c-1" one section: the Code decides. The second end may be shortened, as in "470aa-mm", "460l-31 through 34" and "372-74".
ends as materialized (
    select distinct on (r.usc_title, r.number) r.usc_title, r.number, a.edition, a.file, a.entry as first_entry, b.entry as last_entry
    from (select distinct usc_title, number from sections where not found and number like '%-%') r
    cross join lateral string_to_array(r.number, '-') p(parts)
    cross join lateral generate_series(1, array_length(p.parts, 1) - 1) i(cut)
    cross join lateral (select array_to_string(p.parts[1:i.cut], '-') as first_number, array_to_string(p.parts[i.cut + 1:], '-') as rest) h
    cross join lateral (values (1, h.rest),
        (2, case when h.rest ~ '^[a-z]' then substring(h.first_number from '^\d+') || h.rest end),
        (3, case when h.first_number like '%-%' then regexp_replace(h.first_number, '-[^-]*$', '-') || h.rest end),
        (4, case when h.first_number ~ '^\d+$' and h.rest ~ '^\d+$' and length(h.rest) between 2 and length(h.first_number) - 1 then left(h.first_number, length(h.first_number) - length(h.rest)) || h.rest end)
    ) v(guess, last_number)
    join code a on a.title = r.usc_title and a.number = h.first_number
    join code b on b.title = r.usc_title and b.number = v.last_number and b.edition = a.edition and b.file = a.file and b.entry > a.entry
    order by r.usc_title, r.number, v.guess, a.rank desc, b.entry
),
-- more than 500 sections is a misprint, such as "11705-44706", not a range somebody meant
members as materialized (
    select usc_title, printed_range, number
    from (
        select *, count(*) over (partition by usc_title, printed_range) as sections
        from (
            select distinct e.usc_title, e.number as printed_range, c.number
            from ends e join code c on c.edition = e.edition and c.file = e.file and c.entry between e.first_entry and e.last_entry
        ) d
    ) w
    where sections <= 500
),
older_law as materialized (
    -- one row for a law, however often it is printed
    select m.law_number, array_agg(distinct f.volume::int) as volumes
    from {{ ref('mart_law_margin_number') }} m join {{ source('core', 'law_file') }} f using (file)
    where m.series = 'Public Law' and m.reading = 'fits' and m.law_number is not null
    group by 1
),
rows as (
    select authority_id, position, place, 'code_section' as citation_type, case when act then 'act' when note then 'note' else 'single' end as form,
        case when found then 'found' when number like '%-%' then 'range_not_resolved' else 'not_found' end as status,
        usc_title, number as usc_section, identifier as usc_identifier, in_current_code, first_code_year, last_code_year, null as public_law, null as executive_order, printed
    from sections s
    where found or not exists (select 1 from members m where m.usc_title = s.usc_title and m.printed_range = s.number)
    union all
    select s.authority_id, s.position, s.place, 'code_section', 'range', 'found', s.usc_title, m.number, k.identifier, k.in_current_code, k.first_code_year, k.last_code_year, null, null, s.printed
    from sections s
    join members m on m.usc_title = s.usc_title and m.printed_range = s.number
    join known k on k.title = m.usc_title and k.number = m.number
    where not s.found
    union all
    select authority_id, position, place, case when appendix then 'code_appendix' else 'code_chapter' end, case when act then 'act' when note then 'note' else 'single' end,
        'not_checked', usc_title, case when appendix and not chapter then number end, null, null, null, null, null, null, printed
    from cited where head = 'usc' and (appendix or chapter)
    union all
    select c.authority_id, c.position, c.place, 'public_law', case when c.note then 'note' else 'single' end, case when coalesce(l.law_number, m.law_number) is null then 'not_found' else 'found' end,
        null, null, null, null, null, null, c.number, null, c.printed
    from cited c
    left join {{ source('core', 'public_law') }} l on l.law_type = 'Public Law' and l.law_number = c.number
    -- laws of 1908-1950 by the number in the margin, unless the line prints a page of another volume beside it: "Pub. L. 74-210, 50 Stat. 525" is a misprint for 75-210
    left join older_law m on m.law_number = c.number
        and not exists (select 1 from lines n where n.authority_id = c.authority_id and substring(n.line from '\m' || c.number || '(?: note)?[\s,(]+(\d+)A? Stat')::int <> all (m.volumes))
    where c.head = 'law'
    union all
    select authority_id, position, place, 'executive_order', 'single', 'not_checked', null, null, null, null, null, null, null, number, printed
    from cited where head = 'order'
)
select authority_id, position::int as position, place::int as place, citation_type, form, status, usc_title, usc_section, usc_identifier,
    in_current_code, first_code_year, last_code_year, public_law, executive_order, printed
from rows
