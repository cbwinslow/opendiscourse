-- Which member held each 119th-Congress district, by stable identifiers only (Story 10.6).
-- Path: membership -> post -> division -> division_boundary (119th) ; BioGuide id from
-- person_identifier. Display names are shown but never used to join.
{{ config(materialized='table') }}

select
    m.membership_id,
    m.person_id,
    bg.external_id as bioguide_id,
    p.full_name,
    d.division_id,
    d.ocd_division_id,
    g.geoid as district_geoid,
    db.congress,
    m.role,
    m.start_date as term_start,
    m.end_date as term_end
from {{ source('core', 'membership') }} m
join {{ source('core', 'post') }} po on po.post_id = m.post_id
join {{ source('core', 'division') }} d on d.division_id = po.division_id
join {{ source('core', 'division_boundary') }} db on db.division_id = d.division_id and db.congress = 119
join {{ source('core', 'geography_boundary') }} b on b.boundary_id = db.boundary_id
join {{ source('core', 'geography') }} g on g.geography_id = b.geography_id and g.geography_type = 'congressional_district'
join {{ source('core', 'person') }} p on p.person_id = m.person_id
left join {{ source('core', 'person_identifier') }} bg on bg.person_id = m.person_id and bg.namespace = 'bioguide'
where m.start_date < coalesce(db.valid_to, date '9999-12-31')
  and coalesce(m.end_date, date '9999-12-31') > db.valid_from
