-- Voteview's list of members, each row with its person. The loader leaves a row without a person where Voteview gave the member a second number, as it does after a change of party.
-- The BioGuide ID printed on the row then says who it is: it is an official identifier, and on the 50,806 linked rows that print one it never names another person (2026-12-30).
-- A row whose Voteview number belongs to someone else stays without a person: then the two identifiers disagree. Ephemeral, so that building one table on it needs no other step.
{{ config(materialized='ephemeral') }}

select v.congress, v.chamber, v.icpsr, v.state_abbrev, v.district_code, v.party_code, v.nominate_dim1, v.nominate_number_of_votes, coalesce(v.person_id, i.person_id) as person_id
from {{ source('core', 'voteview_member') }} v
left join {{ source('core', 'person_identifier') }} i on v.person_id is null and i.namespace = 'bioguide' and i.external_id = v.bioguide
    and not exists (select 1 from {{ source('core', 'person_identifier') }} o where o.namespace = 'icpsr' and o.external_id = v.icpsr and o.person_id <> i.person_id)
