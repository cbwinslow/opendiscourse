# Telemetry, logging and run reports

Every `IngestionRun` (all connectors) now records structured events with no per-connector code.

- **Log file:** `$OPENDISCOURSE_LOG_DIR/opendiscourse.jsonl` (default `./logs`, gitignored). One JSON object per line: `at`, `level`, `event`, `message`, `run_id`, `fields`.
- **Run events:** `ingest.run_event` holds the same events for a run: `run_started`, `run_finished` / `run_failed` (with a redacted traceback tail) and `http_call` (method, URL without query string, status, seconds). Deleting a run deletes its events.
- **HTTP timing:** `ingestion.base.client()` and the GovInfo providers attach `telemetry.instrument`. New providers should wrap their `httpx.Client` the same way.
- **Redaction:** API keys, tokens and `Authorization` values are masked in messages, fields and stored errors (`telemetry.redact`). URL query strings are never logged. Telemetry failures never break a load.
- **Reports:** `research-db run-report [--days N] [--stale-hours H] [--json]` shows per-dataset results, failures, runs stuck in `running`, and HTTP problems. `research-db run-report --run-id <id>` shows one run's event timeline.

Adding an event from new code: `from opendiscourse_research.telemetry import emit; emit("my_event", message="...", rows=12)`.

## Command center (every `research-db` command)

`research-db` now starts through `command_tracker.main`, so **every** command, not only ingestion runs, writes `command_started` and `command_finished` events to the same JSON-lines log: command name, redacted arguments, duration, exit code, Python/OS, process id, and a redacted traceback tail on failure. It changes nothing about what a command does or returns, and a logging problem never stops a command.

- `research-db command-report [--days N] [--slow-seconds S] [--json]` shows runs, failures, average and maximum time per command, slow runs, and commands that started but never finished (still running, or killed/crashed).
- Needs no database, so it works before `init-db` and on Windows, macOS and Linux.
- Not yet covered: running the `python -m` modules directly.

### Command history in the database (`research-db runs`)

At the end of every command, one row goes to `ingest.command_run` and its timed steps (spans) to `ingest.span`: each connector run (`kind=run`, with its `run_id`), each HTTP call (`kind=http`, URL host only) and each SQL batch (`kind=sql`: every `executemany` and `COPY`, plus a single statement that affects at least 1,000 rows, from raw psycopg connections and SQLAlchemy sessions). Nested under the step that started them; a SQL span stores the operation, table, input row count and affected row count, never bound values. Spans are kept in memory (at most 5,000 per command) and written once, so recording is cheap and a database problem never breaks or delays a command (the JSON log still has the command events).

- `research-db runs list [--days N] [--command NAME]`: recent commands.
- `research-db runs errors`: commands that exited with an error, with the failure text.
- `research-db runs slowest [--kind run|http]`: the slowest steps.
- `research-db runs show <command_id> [--json]`: one command as an indented call tree.
- Add a custom step from new code: `from opendiscourse_research.spans import span` then `with span("step", "promote votes"): ...`. SQL batches are recorded automatically at the database boundary (`sql_trace.py`); the diagnostic flush pauses tracing so it never records itself.
- **Checkpointing long runs (`spans.flush_partial(command_id)`):** long loaders can checkpoint in-flight spans with `ON CONFLICT DO NOTHING` so a forced kill does not lose the whole step tree (ADR 0013 Stage 3).
- **Optional OpenTelemetry export (`otel.py`):** install the free, Apache 2.0 optional extra (`uv sync --extra otel`) and set `OTEL_EXPORTER_OTLP_ENDPOINT` (plus optional `OTEL_SERVICE_NAME`, default `opendiscourse-research`). Every `spans.span`, `spans.traced`, and `spans.record` call mirrors automatically to OpenTelemetry using the same secret-redacted attributes (host only for HTTP, never bound SQL values). When not installed or unconfigured, PostgreSQL `ingest.span` remains the sole backend with zero overhead.
- Needs the database (`init-db` first); `command-report` keeps working without one.

### Anomalies, status page and retention (`monitor.py`)

- `research-db runs anomalies [--days 30] [--json]` reads the ledgers and the log and flags, each against its own
  recent history: `slow` (latest run of a command over 2x the median of 3+ prior successful runs, at least 30 s),
  `repeated_failure` (2+ consecutive failed runs of one command), `row_band` (latest `rows_parsed`, or
  `rows_inserted` when parsed is not reported, over 2x the median of 3+ prior runs; only high counts are flagged
  because smaller runs are normal for idempotent reruns and incremental updates), `stale` (last success older than
  the catalog `refresh_cadence` allowance), `stuck_run` (`running` over 24 h) and `crashed_command` (a start event
  with no finish whose recorded process id no longer exists). Commands still running (live pid) are listed as
  running, not flagged; starts from before pids were recorded are listed as liveness-unknown; `mcp-run` servers run
  until stopped and are skipped. Cadence wordings not in the mapping are reported as `unassessed_cadence`, never
  treated as fresh.
  Cadence allowances (days): continuous 7, daily 3, business_daily 7, intraday_or_daily 7, weekly 10,
  daily_or_collection_release 10, with_billstatus 10, daily_when_in_session / daily_during_sessions /
  daily_and_filing_schedule / filing_schedule 30, monthly / daily_or_monthly / on_upstream_change / as_votes_occur /
  provider_defined 45, quarterly / quarterly_or_annual / provider release schedule 120, annual / yearly /
  annual_with_incremental_updates / per_election / per_cycle 400, decennial / per redistricting cycle 3700.
  `backfill` and `historical_backfill` have no refresh expectation and stay unassessed on purpose; a test checks
  every cadence wording in `inventory/sources.yaml` and `inventory/contracts/*.yaml` is explicitly classified.
- `research-db runs alert [--days 30] [--file PATH] [--json]`: compares the current anomalies with the set already
  active in `<file>.state.json` (default `logs/alerts.jsonl` beside the telemetry log) and appends one JSON line per
  change (`action` `fired` or `resolved`, with kind, name, detail, first_seen) to the alert file and an `alert`
  event to the telemetry log. Checks are serialized by a file lock and state is replaced atomically, so overlapping
  runs cannot double-alert; a file failure is reported and exits nonzero.
  With `ALERT_WEBHOOK_URL` set (in `.env` or the environment), each changed batch is also POSTed as JSON
  (`source`, `event`, `fired`, `resolved`, `alerts`); the URL is never logged, only its host. Delivery is
  at-least-once: a failed batch stays in `<file>.state.json` and is retried on the next check, and `runs alert`
  exits nonzero while delivery is failing (the local file/state are still updated). The queue is capped at 500
  changes and the request times out after 10 seconds.
- `research-db runs status [--out command-status.html] [--force]`: one static HTML file (inline CSS, no scripts,
  all values escaped) with the anomaly list, recent commands and per-dataset freshness. Refuses to overwrite unless
  `--force`.
- `research-db runs prune [--keep-days 90] [--dry-run]`: deletes commands older than the retention window;
  their spans cascade. Minimum 7 days. Facts and retained artifacts are never touched.
- Scheduling: `scripts/ops/od-command-monitor.{service,timer}` runs daily at 06:30 UTC (plus up to 10 minutes
  delay): the quick data checks (`check-data`), `runs alert`, then `runs status --out logs/command-status.html --force`, then `runs prune --keep-days 90`.
  Linux systemd user units, like the refresh timer; on other platforms call the same three commands from cron or
  the Task Scheduler. The units run `%h/.local/bin/uv` explicitly because a systemd user manager's PATH may not
  include `~/.local/bin`. Installed and enabled on the server on 2026-12-20; its first run fired 8 new alerts
  (all stale datasets), wrote `logs/command-status.html` and pruned 0 commands.
- A check whose data is not loaded reports `not loaded`, never `passed`, and raises no alarm. Named with `--only`, it makes `check-data` exit 2.
- `scripts/ops/od-check-data.{service,timer}` runs every data check, including the slow ones that read whole tables, on Sundays at 14:00 UTC (`check-data --slow`).
  Results are stored in `ingest.data_check`; a failing check stays in `runs anomalies` until it passes.
- Anomaly flags are deterministic comparisons; they describe evidence quality and never label a dataset or person.
