# Telemetry, logging and run reports

Every `IngestionRun` (all connectors) now records structured events with no per-connector code.

- **Log file:** `$OPENDISCOURSE_LOG_DIR/opendiscourse.jsonl` (default `./logs`, gitignored). One JSON object per line: `at`, `level`, `event`, `message`, `run_id`, `fields`.
- **Run events:** `ingest.run_event` holds the same events for a run: `run_started`, `run_finished` / `run_failed` (with a redacted traceback tail) and `http_call` (method, URL without query string, status, seconds). Deleting a run deletes its events.
- **HTTP timing:** `ingestion.base.client()` and the GovInfo providers attach `telemetry.instrument`. New providers should wrap their `httpx.Client` the same way.
- **Redaction:** API keys, tokens and `Authorization` values are masked in messages, fields and stored errors (`telemetry.redact`). URL query strings are never logged. Telemetry failures never break a load.
- **Reports:** `research-db run-report [--days N] [--stale-hours H] [--json]` shows per-dataset results, failures, runs stuck in `running`, and HTTP problems. `research-db run-report --run-id <id>` shows one run's event timeline.

Adding an event from new code: `from opendiscourse_research.telemetry import emit; emit("my_event", message="...", rows=12)`.

## Command center (every `research-db` command)

`research-db` now starts through `command_tracker.main`, so **every** command, not only ingestion runs, writes `command_started` and `command_finished` events to the same JSON-lines log: command name, redacted arguments, duration, exit code, Python/OS, and a redacted traceback tail on failure. It changes nothing about what a command does or returns, and a logging problem never stops a command.

- `research-db command-report [--days N] [--slow-seconds S] [--json]` shows runs, failures, average and maximum time per command, slow runs, and commands that started but never finished (still running, or killed/crashed).
- Needs no database, so it works before `init-db` and on Windows, macOS and Linux.
- Not yet covered: running the `python -m` modules directly.

### Command history in the database (`research-db runs`)

At the end of every command, one row goes to `ingest.command_run` and its timed steps (spans) to `ingest.span`: each connector run (`kind=run`, with its `run_id`) and each HTTP call (`kind=http`, URL host only), nested under the step that started them. Spans are kept in memory (at most 5,000 per command) and written once, so recording is cheap and a database problem never breaks or delays a command (the JSON log still has the command events).

- `research-db runs list [--days N] [--command NAME]`: recent commands.
- `research-db runs errors`: commands that exited with an error, with the failure text.
- `research-db runs slowest [--kind run|http]`: the slowest steps.
- `research-db runs show <command_id> [--json]`: one command as an indented call tree.
- Add a step from new code: `from opendiscourse_research.spans import span` then `with span("sql", "promote votes"): ...`.
- Needs the database (`init-db` first); `command-report` keeps working without one.
