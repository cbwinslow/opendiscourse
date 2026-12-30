-- The authority lines of the Code of Federal Regulations: which law each part (or subpart or section) of the regulations says it rests on, in every edition since 1996, as printed.
-- `authority_id` leads to the citations taken from the line in `mart_authority_citation`. `revised_on` is the date the edition of that title stands for: titles are revised on four dates of the year.
{{ config(materialized='table', indexes=[{'columns': ['cfr_title', 'cfr_part', 'edition']}, {'columns': ['authority_id']}]) }}

select edition, cfr_title, volume, entry, kind as unit, cfr_part, number, heading,
    make_date(edition, case when cfr_title <= 16 then 1 when cfr_title <= 27 then 4 when cfr_title <= 41 then 7 else 10 end, 1) as revised_on,
    authority, md5(authority) as authority_id
from {{ source('core', 'cfr_unit') }}
where authority is not null
