-- A refreshed BILLSTATUS zip is a new artifact version, and each child table keys its
-- rows on source_artifact_id, so loading it beside the old version would duplicate every
-- action, sponsorship, committee, subject, record and promoted row. Drop the older versions'
-- rows for exactly the bills the new version just rewrote, in the same transaction.
WITH actions AS (
  DELETE FROM core.bill_action
  WHERE bill_id = ANY(%(bill_ids)s::uuid[]) AND source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
  RETURNING 1
), sponsorships AS (
  DELETE FROM core.bill_sponsorship
  WHERE bill_id = ANY(%(bill_ids)s::uuid[]) AND source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
  RETURNING 1
), committees AS (
  DELETE FROM core.bill_committee
  WHERE bill_id = ANY(%(bill_ids)s::uuid[]) AND source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
  RETURNING 1
), subjects AS (
  DELETE FROM core.bill_subject
  WHERE bill_id = ANY(%(bill_ids)s::uuid[]) AND source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
  RETURNING 1
), records AS (
  DELETE FROM core.bill_source_record
  WHERE bill_id = ANY(%(bill_ids)s::uuid[]) AND source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
  RETURNING 1
), summaries AS (
  DELETE FROM core.bill_summary
  WHERE bill_id = ANY(%(bill_ids)s::uuid[]) AND source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
  RETURNING 1
), laws AS (
  DELETE FROM core.bill_law
  WHERE bill_id = ANY(%(bill_ids)s::uuid[]) AND source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
  RETURNING 1
), related_bills AS (
  DELETE FROM core.bill_related_bill
  WHERE bill_id = ANY(%(bill_ids)s::uuid[]) AND source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
  RETURNING 1
), amendments AS (
  DELETE FROM core.bill_amendment
  WHERE bill_id = ANY(%(bill_ids)s::uuid[]) AND source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
  RETURNING 1
), amendment_actions AS (
  DELETE FROM core.amendment_action l USING core.bill_amendment a
  WHERE a.bill_id = ANY(%(bill_ids)s::uuid[]) AND a.source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
    AND l.amendment_congress = a.amendment_congress AND l.amendment_type = a.amendment_type AND l.amendment_number = a.amendment_number
    AND l.source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
  RETURNING 1
), amendment_cosponsors AS (
  DELETE FROM core.amendment_cosponsor l USING core.bill_amendment a
  WHERE a.bill_id = ANY(%(bill_ids)s::uuid[]) AND a.source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
    AND l.amendment_congress = a.amendment_congress AND l.amendment_type = a.amendment_type AND l.amendment_number = a.amendment_number
    AND l.source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
  RETURNING 1
), cbo_cost_estimates AS (
  DELETE FROM core.bill_cbo_cost_estimate
  WHERE bill_id = ANY(%(bill_ids)s::uuid[]) AND source_artifact_id = ANY(%(old_artifact_ids)s::uuid[])
  RETURNING 1
)
SELECT
  (SELECT count(*) FROM actions) AS actions,
  (SELECT count(*) FROM sponsorships) AS sponsorships,
  (SELECT count(*) FROM committees) AS committees,
  (SELECT count(*) FROM subjects) AS subjects,
  (SELECT count(*) FROM records) AS records,
  (SELECT count(*) FROM summaries) AS summaries,
  (SELECT count(*) FROM laws) AS laws,
  (SELECT count(*) FROM related_bills) AS related_bills,
  (SELECT count(*) FROM amendments) AS amendments,
  (SELECT count(*) FROM amendment_actions) AS amendment_actions,
  (SELECT count(*) FROM amendment_cosponsors) AS amendment_cosponsors,
  (SELECT count(*) FROM cbo_cost_estimates) AS cbo_cost_estimates;
