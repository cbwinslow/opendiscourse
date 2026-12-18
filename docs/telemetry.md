# Telemetry, logging and run reports

Every `IngestionRun` (all connectors) now records structured events with no per-connector code.

- **Log file:** `$OPENDISCOURSE_LOG_DIR/opendiscourse.jsonl` (default `./logs`, gitignored). One JSON object per line: `at`, `level`, `event`, `message`, `run_id`, `fields`.
- **Run events:** `ingest.run_event` holds the same events for a run: `run_started`, `run_finished` / `run_failed` (with a redacted traceback tail) and `http_call` (method, URL without query string, status, seconds). Deleting a run deletes its events.
- **HTTP timing:** `ingestion.base.client()` and the GovInfo providers attach `telemetry.instrument`. New providers should wrap their `httpx.Client` the same way.
- **Redaction:** API keys, tokens and `Authorization` values are masked in messages, fields and stored errors (`telemetry.redact`). URL query strings are never logged. Telemetry failures never break a load.
- **Reports:** `research-db run-report [--days N] [--stale-hours H] [--json]` shows per-dataset results, failures, runs stuck in `running`, and HTTP problems. `research-db run-report --run-id <id>` shows one run's event timeline.

Adding an event from new code: `from opendiscourse_research.telemetry import emit; emit("my_event", message="...", rows=12)`.
