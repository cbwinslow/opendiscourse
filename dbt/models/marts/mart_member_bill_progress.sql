-- One row per sponsor and Congress: how many of the member's own bills left committee, passed and became law, and how many drew the other party.
-- Counts only, no score. A member whose text was enacted inside someone else's bill gets no credit for it here.
select
    b.sponsor_person_id as person_id, b.sponsor_bioguide_id as bioguide_id, p.full_name, b.congress,
    max(b.sponsor_party) as party, max(b.sponsor_state) as state,
    count(*) as introduced,
    count(*) filter (where b.reported_on is not null or b.discharged_on is not null) as left_committee,
    count(*) filter (where b.passed_house_on is not null or b.passed_senate_on is not null) as passed_a_chamber,
    count(*) filter (where b.became_law_on is not null) as became_law,
    count(*) filter (where b.other_party_cosponsors > 0) as with_other_party_cosponsor,
    mode() within group (order by b.policy_area) as most_common_policy_area,
    'established'::text as reliability_tier, 'v1'::text as metric_version
from {{ ref('mart_federal_bill_progress') }} b
left join {{ source('core', 'person') }} p on p.person_id = b.sponsor_person_id
where b.can_become_law and b.sponsor_bioguide_id is not null
group by b.sponsor_person_id, b.sponsor_bioguide_id, p.full_name, b.congress
