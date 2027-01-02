# Dagster: every load on one screen

Dagster shows each load in `inventory/build.yaml`, what it needs, and how its last run ended. For now it only watches: it cannot start a load
([decision and stages](adr/0013-dagster-and-opentelemetry.md)). Loads are still run with `research-db`.

## Start it

On any system, from the project folder:

```bash
uv sync --extra orchestration
uv run --extra orchestration dagster dev -m opendiscourse_research.orchestration
```

Then open <http://127.0.0.1:3000>. On a Linux server that should keep it running:

```bash
cp scripts/ops/od-dagster-*.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now od-dagster-web od-dagster-daemon
```

The address is then <http://127.0.0.1:3070>. It answers only on that machine and has no login, so do not open it to a network.
From another computer use `ssh -L 3070:127.0.0.1:3070 SERVER`.

## Read it

- **Lineage** (Assets, then "View global asset lineage") shows which load needs which.
- The check `last_run` is green when the newest run loaded everything, a warning when it loaded with gaps, and an error when it failed. The entry gives the reason and
  the command id; `research-db runs show ID` prints its steps.
- `finished` is when the load ended. The time Dagster prints beside an entry is when it was copied.
- A load of several years has one entry per year. Its check shows the newest run, not whether every year is loaded: use `research-db build --list` for that.

## Limits

- Only finished commands appear, two to four minutes late. Running jobs and progress come with a later stage.
- Only a command written exactly as in `build.yaml` counts. A run with other options, such as `--limit`, is counted in the sensor's log and not shown.
- If the copier is stopped in the middle of a batch, it copies that batch again, so an entry can appear twice with the same command id.
- The history starts at the oldest row of `ingest.command_run`, which is kept 90 days. About 200 commands a minute are copied on first start.
- Dagster's usage reporting is off in `scripts/ops/dagster.yaml`. `dagster dev` without that file as `$DAGSTER_HOME/dagster.yaml` has it on.

## Keeping loaded sources up to date

Until Dagster starts loads itself (ADR 0013, stage 5), two systemd user timers do it. Both commands share one lock, so they never run together.

| Timer | Command | What it covers |
|---|---|---|
| `od-refresh-congress` (05:15 UTC) | `research-db refresh-congress` | Members, bills, votes, nominations and laws of the current Congress, and of the last one for six months |
| `od-refresh-sources` (10:30 UTC, Sunday 18:00) | `research-db refresh-sources` | Every other loaded step of `inventory/build.yaml` whose `refresh_days` have passed, most overdue first; no new load after 6 hours |

`refresh-sources --dry-run` shows what is due. It never starts a source that is not loaded; it names it. A new year or cycle that
fails is reported as perhaps not published yet, with its error, and asked again after a week at most; after 180 days it counts as failed. A step that is not refreshed in twice its interval plus two days
shows as `stale` in `research-db runs anomalies` and in the alerts. It does not rebuild the dbt marts.

Install: copy `scripts/ops/od-refresh-sources.*` to `~/.config/systemd/user/`, then `systemctl --user daemon-reload` and
`systemctl --user enable --now od-refresh-sources.timer`.
