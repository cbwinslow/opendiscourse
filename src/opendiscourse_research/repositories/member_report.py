"""Read-only SQL for the member report. Every statement is keyed by person_id, never by name."""

PERSON = (
    "SELECT p.person_id, p.full_name, i.external_id AS bioguide_id FROM core.person_identifier i "
    "JOIN core.person p USING (person_id) WHERE i.namespace = 'bioguide' AND i.external_id = %s"
)
# A member who changed party has two Voteview rows in that Congress, the second without a person: the BioGuide ID finds it, and the row with more votes counts.
# Voteview leaves out delegates in most Congresses; their report card, built from the published terms, has the others. A delegate has no numbered district.
SERVICE = (
    "WITH listed AS ("
    "SELECT DISTINCT ON (congress, chamber) congress, chamber, state_abbrev AS state, district_code AS district, "
    "CASE party_code WHEN 100 THEN 'D' WHEN 200 THEN 'R' WHEN 328 THEN 'I' ELSE party_code::text END AS party "
    "FROM core.voteview_member v WHERE chamber IN ('house', 'senate') AND (person_id = %(person)s OR person_id IS NULL AND bioguide IN "
    "(SELECT external_id FROM core.person_identifier WHERE namespace = 'bioguide' AND person_id = %(person)s) "
    "AND NOT EXISTS (SELECT 1 FROM core.person_identifier o WHERE o.namespace = 'icpsr' AND o.external_id = v.icpsr AND o.person_id <> %(person)s)) "
    "ORDER BY congress, chamber, nominate_number_of_votes DESC NULLS LAST, icpsr DESC) "
    "SELECT * FROM listed UNION ALL SELECT DISTINCT c.congress, c.chamber, c.state, 0, c.party FROM mart.mart_member_report_card c "
    "WHERE c.person_id = %(person)s AND NOT EXISTS (SELECT 1 FROM listed l WHERE l.congress = c.congress AND l.chamber = c.chamber) ORDER BY congress DESC, chamber"
)
VOTING = (
    "SELECT legislative_session AS congress, chamber, total_recorded_votes, attended_votes, attendance_rate, yea_votes, nay_votes, "
    "not_voting_votes, split_party_agreement_rate FROM mart.mart_member_voting_profile WHERE person_id = %(person)s "
    "ORDER BY legislative_session::int DESC, chamber"
)
CARD = (
    "SELECT to_jsonb(c)->>'also_listed_as' AS also_listed_as, measure, unit, numerator, denominator, value, peer_median, peer_members, comparison, fec_candidate_id, election_cycle, reliability_tier, metric_version "
    "FROM mart.mart_member_report_card c WHERE person_id = %(person)s AND congress = %(congress)s AND chamber = %(chamber)s ORDER BY fec_candidate_id NULLS FIRST, measure_order"
)
KEY_VOTES = (
    "SELECT v.occurred_at::date AS voted_on, v.chamber, b.bill_type, b.bill_number, b.title AS bill_title, v.question, m.position, "
    "v.result, v.external_id AS roll_call FROM fact.member_vote m JOIN core.roll_call v USING (roll_call_id) "
    "LEFT JOIN core.bill b ON b.bill_id = v.bill_id WHERE m.person_id = %(person)s AND v.jurisdiction = 'us' "
    "AND v.legislative_session = %(congress)s::text AND v.vote_kind = 'passage' ORDER BY v.occurred_at DESC, v.external_id DESC LIMIT %(limit)s"
)
BILL_COUNTS = (
    "SELECT legislative_session AS congress, bills_sponsored, bills_cosponsored, sponsored_enacted_laws, cosponsored_enacted_laws "
    "FROM mart.mart_member_legislative_profile WHERE person_id = %(person)s ORDER BY legislative_session::int DESC"
)
SPONSORED = (
    "SELECT b.bill_type, b.bill_number, b.title, b.introduced_date, b.latest_action, "
    "EXISTS (SELECT 1 FROM mart.mart_federal_bill_progress g WHERE g.bill_id = b.bill_id AND g.became_law_on IS NOT NULL) AS is_enacted_law, "
    "(SELECT count(DISTINCT c.member_external_id) FROM core.bill_sponsorship c WHERE c.bill_id = b.bill_id AND c.role = 'cosponsor') AS cosponsor_count "
    "FROM core.bill b WHERE b.jurisdiction = 'us' AND b.legislative_session = %(congress)s::text AND b.bill_id IN "
    "(SELECT bill_id FROM core.bill_sponsorship WHERE person_id = %(person)s AND role = 'sponsor') "
    "ORDER BY is_enacted_law DESC, b.introduced_date DESC, b.bill_number DESC LIMIT %(limit)s"
)
COMMITTEES = (
    "SELECT committee_name, committee_chamber, committee_kind, committee_title, committee_rank FROM mart.mart_member_current_committees "
    "WHERE person_id = %(person)s ORDER BY committee_kind, committee_name"
)
FINANCE = (
    "SELECT cycle, fec_candidate_id, total_receipts, individual_contributions, pac_contributions, candidate_contributions, "
    "total_disbursements, cash_on_hand_end FROM mart.mart_member_campaign_finance WHERE person_id = %(person)s ORDER BY cycle DESC, fec_candidate_id"
)
PACS = (
    "SELECT committee_id, committee_name, connected_org_name, sum(contribution_amount) AS contributed "
    "FROM mart.mart_member_pac_transfers WHERE person_id = %(person)s AND cycle = ANY(%(cycles)s) "
    "GROUP BY 1, 2, 3 HAVING sum(contribution_amount) > 0 ORDER BY 4 DESC LIMIT %(limit)s"
)
OUTSIDE = (
    "SELECT cycle, sum(contribution_amount) AS pac_contributions, sum(independent_support_amount) AS spent_supporting, "
    "sum(independent_oppose_amount) AS spent_opposing FROM mart.mart_member_pac_transfers WHERE person_id = %(person)s GROUP BY 1 ORDER BY 1 DESC"
)
LOBBYING = (
    "WITH mine AS MATERIALIZED (SELECT b.bill_id FROM core.bill b WHERE b.jurisdiction = 'us' AND b.legislative_session = %(congress)s::text "
    "AND b.bill_id IN (SELECT bill_id FROM core.bill_sponsorship WHERE person_id = %(person)s AND role = 'sponsor')), "
    "named AS MATERIALIZED (SELECT l.* FROM mart.mart_lobbying_bill_links l JOIN mine USING (bill_id)) "
    "SELECT coalesce(d.metadata->'client'->>'name', d.metadata->>'client_name') AS client_name, count(DISTINCT n.filing_uuid) AS filings, "
    "count(DISTINCT n.filing_uuid) FILTER (WHERE n.earlier_law_congress IS NOT NULL) AS may_mean_an_earlier_law, "
    "count(DISTINCT n.bill_id) AS bills_named, min(n.filing_year) AS first_year, max(n.filing_year) AS last_year "
    "FROM named n JOIN core.document d USING (document_id) GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT %(limit)s"
)
DISTRICT = (
    "WITH shown AS (SELECT max(boundary_vintage) AS vintage FROM mart.mart_district_metric_history WHERE boundary_vintage <= %(vintage)s), "
    "geo AS (SELECT CASE WHEN EXISTS (SELECT 1 FROM mart.mart_district_metric_history h, shown WHERE h.boundary_vintage = shown.vintage "
    "AND h.district_geoid = %(geoid)s) THEN %(geoid)s ELSE left(%(geoid)s, 2) || '00' END AS geoid) "
    "SELECT DISTINCT ON (h.metric_id) h.metric_id, h.unit, h.value, h.margin_of_error, h.release_year, h.period_start, h.period_end, "
    "h.district_geoid, h.boundary_vintage FROM mart.mart_district_metric_history h, shown, geo "
    "WHERE h.boundary_vintage = shown.vintage AND h.district_geoid = geo.geoid ORDER BY h.metric_id, h.release_year DESC"
)
AWARDS = (
    "WITH place AS (SELECT geography_id FROM core.geography WHERE geography_type = 'congressional_district' AND geoid IN (%(geoid)s, left(%(geoid)s, 2) || '00')), "
    "rows AS MATERIALIZED (SELECT t.*, max(t.snapshot_date) OVER (PARTITION BY t.fiscal_year) AS newest FROM fact.award_district_total t JOIN place USING (geography_id) "
    "WHERE t.scope = 'place_of_performance' AND t.fiscal_year = ANY(%(years)s)) "
    "SELECT fiscal_year, award_group, obligated_amount FROM rows WHERE snapshot_date = newest ORDER BY 1 DESC, 2"
)
TRADES = (
    "SELECT traded_on, filed_on, days_to_report, owner, asset, transaction_type, amount_text, canonical_url FROM mart.mart_member_trades "
    "WHERE person_id = %(person)s AND filed_on >= %(start)s AND filed_on < %(end)s ORDER BY traded_on DESC NULLS LAST, asset LIMIT %(limit)s"
)
TRADE_YEARS = (
    "SELECT filing_year, count(*) AS trades, count(*) FILTER (WHERE transaction_type = 'purchase') AS purchases, "
    "count(*) FILTER (WHERE transaction_type = 'sale') AS sales, count(*) FILTER (WHERE days_to_report > 45) AS reported_after_45_days "
    "FROM mart.mart_member_trades WHERE person_id = %(person)s GROUP BY 1 ORDER BY 1 DESC"
)
LOADED = "SELECT min(filing_year) AS first_year, max(filing_year) AS last_year, count(DISTINCT filing_uuid) AS filings FROM mart.mart_lobbying_bill_links"
