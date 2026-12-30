-- The numbers of the laws of 1901-1950 (57th-81st Congress), which the Statutes at Large print only in the margin ("[Public, No. 271.]"). GovInfo gives these laws no number.
-- They come from scanned pages, so `core.law_document.law_number` stays empty and every number here says how far to trust it, in `reading`:
--   fits           it stands in order between its neighbours in the volume, and no other law of its series has it
--   out_of_order   it does not, most often because a digit was misread (835 for 535)
--   used_twice     another law of the same Congress (until 1907: session) and series has the same number; one of the two was misread
-- Laws without a readable number are not here. Public and private laws are counted apart, and so were resolutions until 1941. Until the 59th Congress each session began again at 1:
-- use `session` there; `law_number` (such as 74-271) is only given where it is unambiguous.
{{ config(materialized='table', indexes=[{'columns': ['file', 'document']}, {'columns': ['congress', 'series', 'number']}]) }}

with line as (
    select d.file, d.document, d.congress, d.session, case when d.congress < 60 then d.session else '' end as counted_in, f.volume, d.document_date, d.printed_number, d.citation, d.title, p.piece, l.place, trim(l.line) as printed_line,
        regexp_match(l.line, '^\W*(P[ur]b?l?ic|Pubic|Private|Pub\.?|Priv\.?)\W*(Resolution|Res\.?|La\w+)?\W*(?:N[o0]s?\W*)?([0-9]{1,4})\W*$', 'i') as found
    from {{ source('core', 'law_document') }} d
    join {{ source('core', 'law_file') }} f using (file)
    join {{ source('core', 'law_piece') }} p on p.file = d.file and p.document = d.document and p.piece <= 2 and p.margin_notes <> ''
    cross join lateral regexp_split_to_table(p.margin_notes, E'\n') with ordinality l (line, place)
    where d.congress between 57 and 81 and d.kind in ('law', 'resolution') and d.law_number is null
), one as (
    select distinct on (file, document) *,
        case when found[1] ~* '^priv' then 'Private' else 'Public' end || case when found[2] ~* '^res' then ' Resolution' else ' Law' end as series,
        found[3]::int as number
    from line where found is not null
    order by file, document, piece, place
), beside as (
    select *,
        lag(number, 1) over w as b1, lag(number, 2) over w as b2, lag(number, 3) over w as b3,
        lead(number, 1) over w as a1, lead(number, 2) over w as a2, lead(number, 3) over w as a3
    from one
    window w as (partition by congress, counted_in, series order by volume, file, document)
), used as (
    -- a law that a volume prints twice is one law
    select congress, counted_in, series, number, count(distinct (document_date, printed_number, title)) as laws from one group by 1, 2, 3, 4
)
select b.file, b.document, congress, b.session, series, number, case when congress >= 60 then congress || '-' || number end as law_number, b.document_date, b.printed_number, b.citation, b.title, b.printed_line,
    case
        -- the middle one of three neighbours on each side, so that one misread neighbour does not spoil a good number
        when b.number < greatest(least(b.b1, b.b2), least(greatest(b.b1, b.b2), b.b3)) or b.number > greatest(least(b.a1, b.a2), least(greatest(b.a1, b.a2), b.a3)) then 'out_of_order'
        when u.laws > 1 then 'used_twice'
        else 'fits'
    end as reading
from beside b
join used u using (congress, counted_in, series, number)
