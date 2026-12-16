-- Mark stale 'running' ledger rows older than %(older_than_hours)s hours as failed (R11).
-- Never deletes any run row; records the cutoff and reason in error_message.
UPDATE ingest.run
SET status = 'failed',
    finished_at = now(),
    error_message = COALESCE(error_message || '; ', '') || %(reason)s
WHERE status = 'running'
  AND started_at < now() - make_interval(hours => %(older_than_hours)s)
  AND (%(dataset_id)s::text IS NULL OR dataset_id = %(dataset_id)s::text)
RETURNING run_id, dataset_id, started_at;
