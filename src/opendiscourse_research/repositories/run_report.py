"""SQL for the ingestion run report: per-dataset health, failures, stale runs and events."""

from __future__ import annotations

BY_DATASET = """
SELECT dataset_id,
       count(*) AS runs,
       count(*) FILTER (WHERE status = 'succeeded') AS succeeded,
       count(*) FILTER (WHERE status = 'failed') AS failed,
       count(*) FILTER (WHERE status = 'partial') AS partial,
       count(*) FILTER (WHERE status = 'running') AS running,
       max(finished_at) FILTER (WHERE status IN ('succeeded', 'partial')) AS last_success,
       round(avg(extract(epoch FROM finished_at - started_at))
             FILTER (WHERE finished_at IS NOT NULL)::numeric, 1) AS avg_seconds,
       coalesce(sum(record_count), 0) AS records
FROM ingest.run
WHERE started_at >= now() - make_interval(days => %(days)s)
GROUP BY dataset_id
ORDER BY count(*) FILTER (WHERE status = 'failed') DESC, dataset_id
"""

RECENT_FAILURES = """
SELECT run_id, dataset_id, started_at, finished_at, error_message
FROM ingest.run
WHERE status = 'failed' AND started_at >= now() - make_interval(days => %(days)s)
ORDER BY started_at DESC
LIMIT %(limit)s
"""

STALE_RUNNING = """
SELECT run_id, dataset_id, started_at
FROM ingest.run
WHERE status = 'running' AND started_at < now() - make_interval(hours => %(hours)s)
ORDER BY started_at
"""

EVENT_COUNTS = """
SELECT level, event, count(*) AS n
FROM ingest.run_event
WHERE at >= now() - make_interval(days => %(days)s) AND level IN ('warning', 'error')
GROUP BY level, event
ORDER BY n DESC
LIMIT 20
"""

HTTP_PROBLEMS = """
SELECT fields->>'url' AS url, (fields->>'status')::int AS status, count(*) AS n,
       round(max((fields->>'seconds')::numeric), 1) AS max_seconds
FROM ingest.run_event
WHERE event = 'http_call' AND level = 'warning'
  AND at >= now() - make_interval(days => %(days)s)
GROUP BY 1, 2
ORDER BY n DESC
LIMIT 15
"""

RUN_EVENTS = """
SELECT at, level, event, message, fields
FROM ingest.run_event
WHERE run_id = %(run_id)s
ORDER BY event_id
LIMIT %(limit)s
"""
