"""Read-only SQL for the law dossier. A law is found by its number, a bill by its identifier."""

# The publisher's files for three bills also name a law of another Congress; a private law may bear the number of a public one.
BILLS = (
    "SELECT DISTINCT b.bill_id, b.legislative_session AS congress, b.bill_type, b.bill_number, b.title, b.introduced_date "
    "FROM core.bill_law l JOIN core.bill b USING (bill_id) WHERE l.law_number = %(law)s AND l.law_type = 'Public Law' "
    "AND b.jurisdiction = 'us' AND b.legislative_session = split_part(l.law_number, '-', 1) ORDER BY b.bill_type, b.bill_number"
)
# A sponsor not linked to a person keeps the printed name; the loaders store it under one of two keys.
SPONSORS = (
    "SELECT role, count(DISTINCT member_external_id) AS members, CASE role WHEN 'sponsor' THEN min(coalesce(p.full_name, s.metadata->>'full_name', s.metadata->>'name', s.member_external_id)) END AS name "
    "FROM core.bill_sponsorship s LEFT JOIN core.person p USING (person_id) WHERE bill_id = %(bill)s GROUP BY role ORDER BY role DESC"
)
# The numeric codes are the Library of Congress's own marks for passage, agreement between the chambers, the President and the law.
STEPS = (
    "SELECT DISTINCT (action_date AT TIME ZONE 'UTC')::date AS day, (metadata->>'action_code')::int AS code, description FROM core.bill_action "
    "WHERE bill_id = %(bill)s AND metadata->>'action_code' ~ '^(8000|9000|17000|18000|19500|20500|21000|22000|23000|28000|29000|3[1-9]000)$' ORDER BY 1, 2, 3 DESC"
)
# The House publishes the bill's title of that day as the text of the vote, the Senate in a field of its own. The published day is Eastern; the clock time is UTC.
VOTES = (
    "SELECT r.roll_call_id, r.chamber, coalesce(r.action_date, (r.occurred_at AT TIME ZONE 'UTC')::date) AS voted_on, r.vote_kind, r.question, r.result, r.yea_total, r.nay_total, r.external_id AS roll_call, "
    "coalesce(nullif(r.document_title, ''), nullif(r.document_short_title, ''), nullif(r.vote_title, ''), "
    "CASE r.chamber WHEN 'house' THEN coalesce(nullif(r.vote_question_text, ''), nullif(r.vote_description, '')) END) AS title_then, "
    "p.party, p.yes, p.no, p.other "
    "FROM core.roll_call r LEFT JOIN LATERAL (SELECT coalesce(nullif(party_at_vote, ''), 'not recorded') AS party, count(*) FILTER (WHERE position = 'yes') AS yes, "
    "count(*) FILTER (WHERE position = 'no') AS no, count(*) FILTER (WHERE position NOT IN ('yes', 'no')) AS other "
    "FROM fact.member_vote WHERE roll_call_id = r.roll_call_id GROUP BY 1) p ON r.vote_kind = 'passage' "
    "WHERE r.bill_id = %(bill)s ORDER BY r.occurred_at, r.external_id, p.party"
)
# Read through to_jsonb: the mark for a doubtful link is missing in a table built by older code.
LOBBYING = (
    "SELECT count(DISTINCT filing_uuid) AS reports, count(DISTINCT client_organization_id) AS clients, count(DISTINCT registrant_organization_id) AS firms, "
    "min(filing_year) AS first_year, max(filing_year) AS last_year, bool_or(to_jsonb(l) ? 'earlier_law_congress') AS doubt_checked, "
    "count(DISTINCT filing_uuid) FILTER (WHERE to_jsonb(l)->>'earlier_law_congress' IS NOT NULL) AS doubtful_reports "
    "FROM mart.mart_lobbying_bill_links l WHERE bill_id = %(bill)s"
)
CLIENTS = (
    "WITH top AS MATERIALIZED (SELECT client_organization_id AS organization_id, count(DISTINCT filing_uuid) AS reports, min(filing_year) AS first_year, "
    "max(filing_year) AS last_year FROM mart.mart_lobbying_bill_links WHERE bill_id = %(bill)s AND client_organization_id IS NOT NULL GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT %(limit)s) "
    "SELECT o.name, top.reports, top.first_year, top.last_year FROM top LEFT JOIN core.organization o USING (organization_id) ORDER BY top.reports DESC, o.name"
)
# The publisher lists one estimate twice when its address changed from http to https.
COST_ESTIMATES = (
    "SELECT * FROM (SELECT DISTINCT ON (regexp_replace(source_url, '^https?://(www\\.)?', '')) published_at::date AS published_on, title, "
    "btrim(regexp_replace(coalesce(description, ''), '<[^>]+>', '', 'g')) AS description, source_url FROM core.bill_cbo_cost_estimate WHERE bill_id = %(bill)s "
    "ORDER BY regexp_replace(source_url, '^https?://(www\\.)?', ''), source_url LIKE 'https:%%' DESC) e ORDER BY published_on, source_url"
)
