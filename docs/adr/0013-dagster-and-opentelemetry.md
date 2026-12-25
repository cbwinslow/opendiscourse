# ADR 0013: Dagster runs the loads, OpenTelemetry records them

Status: accepted 2026-12-25 by the operator. Amends ADR 0004 (tool table: Prefect "not needed yet", `dlt`).

## Problem
Measured on the server on 2026-12-25:
- 38 shell scripts outside the repository run the loads. They wait for each other with `systemctl is-active` loops and by searching log files for words such as `DONE`.
  Two units had failed and `runs anomalies` listed neither. `wait_calm` exists because too many jobs at once hung the server on 2026-12-24.
- Spans are written when a command ends, at most 5,000 of them. 30 commands reached the limit, and a crash loses the whole tree. Nothing shows the progress of a running load.
- 17 of 129 commands that failed (exit code 1) recorded no reason. Exit code 2 can mean "loaded with gaps" or wrong usage.
- Alerts go to a file; no address is set.
- 29 of 31 charters say in words how to see that a publisher issued something new. No code reads them; `stale` only compares our own age with a cadence.

ADR 0004 said to revisit an orchestrator when many sources need scheduling. `inventory/build.yaml` now has 79 steps.

## Options for running loads
| Option | For | Against |
|---|---|---|
| A. Extend `research-db build` and systemd | Nothing to install | We write and maintain queues, limits, retries and a screen ourselves |
| **B. Dagster (chosen)** | Built around datasets and what they need; free version has schedules, sensors, limits on parallel runs, retries, lineage and a screen; starts our commands as they are | Two more services; alert rules, logins and column lineage are paid; Prefect announced on 2026-07-13 that it is buying Dagster Labs |
| C. Prefect | Lighter | Built around tasks, so dataset history stays our work |

Both are Apache 2.0. In a trial resolution on 2026-12-25 neither brought in `orjson`, the reason Prefect and `dlt` were removed.

## Decision
1. **Dagster (open source, self-hosted) becomes the scheduler.** `research-db` commands stay the unit of work and `inventory/build.yaml` stays the only list of loads:
   the Dagster assets are generated from it. No loader imports Dagster, so removing it costs one module and two services.
2. **OpenTelemetry replaces the engine under `spans.py`.** `span` and `traced` keep their names. PostgreSQL stays the first place spans go, so a stranger needs nothing else;
   sending them to a collector is off unless set. Bulk `COPY` keeps our own hook, because the psycopg instrumentation does not time it.
   Rules stay: host only for web requests, never bound values.
3. **dbt stays** for report views. **`dlt` may be used for a new paged web feed**, writing `stage` only. Existing loaders are not rewritten.
4. **Our alerts and data checks stay** the authority; Dagster's paid alert rules are not needed.

## Stages
| Stage | What | Done when |
|---|---|---|
| 1. Watch only | Every step shown with its needs and newest result. Cannot start a load | The history on screen equals `ingest.command_run` |
| 2. Alerts and reasons | Alerts delivered; failed `od-*` units reported; every failure has a reason; code 2 has one meaning | A forced failure reaches the operator |
| 3. OpenTelemetry | Spans saved while a command runs, limits on what is kept, a waterfall view, progress and speed | Stopping a load by force leaves its steps readable |
| 4. First group in Dagster | One small group, with limits on parallel runs and a pause for backups and busy disks | A failure, a stop and a restart each end correctly |
| 5. The rest | Daily refresh and remaining loads; the 38 scripts and old timers retired | No load is started outside Dagster or by hand |
| 6. New releases | One check per publisher, from the charters. It alerts and does not load by itself | Each charter's check runs or says why it cannot |
| 7. One screen | Jobs, inventory, freshness and alerts together | The operator can answer "what is running, what failed, what is new" in one place |

Stop before stage 5 if stage 4 cannot restart safely or slows the server.

## Consequences
- Stages 1 to 3 keep Dagster's own history in SQLite under `.dagster/`: it is a copy and can be rebuilt. Stage 4 makes it a real run record, and it then moves to PostgreSQL in a database of its own;
  creating that needs the operator's yes.
- Dagster stamps a copied run with the time it was copied. The real time is in the entry's `finished` field, so Dagster's own freshness rules must not be used before stage 4.
- The database disk had 302 GB free against a floor of 300 GB. Stage 3 must set how long spans are kept before it stores more of them.
- To undo: stop the two services, delete the module, `.dagster/` and `.venv-dagster/`.
