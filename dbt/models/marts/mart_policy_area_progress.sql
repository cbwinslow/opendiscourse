-- One row per Congress and official topic (policy area): how many bills that can become law were introduced, and how far they got.
-- Resolutions that cannot become law are left out. The current Congress is not finished, so its shares are too low to compare with older ones.
select
    congress, coalesce(policy_area, '(no topic given)') as policy_area,
    count(*) as introduced,
    count(*) filter (where reported_on is not null or discharged_on is not null) as left_committee,
    count(*) filter (where passed_house_on is not null or passed_senate_on is not null) as passed_a_chamber,
    count(*) filter (where passed_house_on is not null and passed_senate_on is not null) as passed_both_chambers,
    count(*) filter (where became_law_on is not null) as became_law,
    round(100.0 * count(*) filter (where became_law_on is not null) / count(*), 2) as became_law_percent,
    count(*) filter (where other_party_cosponsors > 0) as with_other_party_cosponsor,
    count(*) filter (where other_party_cosponsors is not null) as with_major_party_sponsor,
    percentile_cont(0.5) within group (order by days_to_law) filter (where became_law_on is not null) as median_days_to_law,
    'established'::text as reliability_tier, 'v1'::text as metric_version
from {{ ref('mart_federal_bill_progress') }}
where can_become_law
group by 1, 2
