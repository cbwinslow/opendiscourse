"""Command-center follow-ups: anomaly flags, static HTML status page and history pruning."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from db_cluster import cloned_database

from opendiscourse_research import monitor
from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def _cmd(command: str, at: datetime, seconds: float = 1.0, exit_code: int = 0, error: str = "") -> dict:
    return {
        "command_id": uuid.uuid4().hex[:12],
        "command": command,
        "started_at": at,
        "seconds": seconds,
        "exit_code": exit_code,
        "error": error,
    }


def _target(dataset: str, at: datetime, parsed: int, status: str = "succeeded", target: str = "t") -> dict:
    return {
        "dataset_id": dataset,
        "target": target,
        "coverage_key": "",
        "status": status,
        "rows_parsed": parsed,
        "rows_inserted": parsed,
        "recorded_at": at,
        "run_id": uuid.uuid4(),
    }


class TestPure:
    def test_cadence_wording_known_and_unknown(self) -> None:
        assert monitor.parse_cadence("weekly") == 10
        assert monitor.parse_cadence("  Annual ") == 400
        assert monitor.parse_cadence("business_daily") == 7
        assert monitor.parse_cadence("decennial") == 3700
        assert monitor.parse_cadence("per redistricting cycle") == 3700
        assert monitor.parse_cadence("daily_when_in_session") == 30
        assert monitor.parse_cadence("backfill") is None
        assert monitor.parse_cadence("not a real cadence") is None
        assert monitor.parse_cadence(None) is None

    def test_every_inventory_cadence_is_assessed_or_explicitly_unassessed(self) -> None:
        import yaml

        sources = yaml.safe_load(
            (Path(__file__).resolve().parents[1] / "inventory/sources.yaml").read_text(encoding="utf-8")
        )
        cadences = {
            str(dataset["cadence"]).strip().lower()
            for provider in sources["providers"]
            for dataset in provider.get("datasets", []) or []
            if dataset.get("cadence")
        }
        contracts_dir = Path(__file__).resolve().parents[1] / "inventory/contracts"
        for path in contracts_dir.glob("*.yaml"):
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            for contract in data.get("contracts", []) or []:
                if contract.get("cadence"):
                    cadences.add(str(contract["cadence"]).strip().lower())
        unassessed = {c for c in cadences if monitor.parse_cadence(c) is None}
        # A new wording must be given an allowance or listed in KNOWN_UNASSESSED_CADENCES.
        assert unassessed <= monitor.KNOWN_UNASSESSED_CADENCES, unassessed - monitor.KNOWN_UNASSESSED_CADENCES

    def test_slow_run_flagged_against_its_own_median(self) -> None:
        base = [10.0, 11.0, 9.0, 10.0]
        rows = [_cmd("sync-x", NOW - timedelta(hours=i + 1), s) for i, s in enumerate(base)]
        rows.append(_cmd("sync-x", NOW, 60.0))
        flags = monitor.slow_runs(sorted(rows, key=lambda r: r["started_at"]))
        assert len(flags) == 1 and flags[0]["kind"] == "slow" and flags[0]["baseline_seconds"] == 10.0

    def test_slow_run_needs_three_prior_and_the_floor(self) -> None:
        two_prior = [_cmd("c", NOW - timedelta(hours=2), 10.0), _cmd("c", NOW - timedelta(hours=1), 10.0),
                     _cmd("c", NOW, 999.0)]
        assert monitor.slow_runs(two_prior) == []
        small = [_cmd("c", NOW - timedelta(hours=i + 1), 1.0) for i in range(4)] + [_cmd("c", NOW, 9.0)]
        assert monitor.slow_runs(small) == []  # below the 30s floor
        failed_priors = [_cmd("c", NOW - timedelta(hours=i + 1), 5.0, exit_code=1) for i in range(4)]
        assert monitor.slow_runs(failed_priors + [_cmd("c", NOW, 200.0)]) == []

    def test_failure_streak_counts_only_trailing_failures(self) -> None:
        rows = [
            _cmd("c", NOW - timedelta(hours=4), exit_code=1),
            _cmd("c", NOW - timedelta(hours=3), exit_code=0),
            _cmd("c", NOW - timedelta(hours=2), exit_code=1, error="boom 1"),
            _cmd("c", NOW - timedelta(hours=1), exit_code=1, error="boom 2"),
        ]
        flags = monitor.failure_streaks(rows)
        assert len(flags) == 1 and flags[0]["streak"] == 2 and "boom 2" in flags[0]["error"]

    def test_single_failure_is_not_a_streak(self) -> None:
        assert monitor.failure_streaks([_cmd("c", NOW, exit_code=1)]) == []

    def test_partial_refresh_is_flagged_only_after_a_week(self) -> None:
        def runs(*codes: int, command: str = "refresh-congress") -> list[dict]:
            return [_cmd(command, NOW - timedelta(days=i), exit_code=c) for i, c in enumerate(codes)]

        assert monitor.failure_streaks(runs(2, 2, 0)) == []
        assert monitor.failure_streaks(runs(*[2] * 6)) == []
        assert len(monitor.failure_streaks(runs(*[2] * 7))) == 1
        assert len(monitor.failure_streaks(runs(1, 2, 1))) == 1  # real failures still count
        assert len(monitor.failure_streaks(runs(2, 2, command="run-plan"))) == 1  # exit 2 is an error elsewhere

    def test_row_band_flags_only_unusually_high_counts(self) -> None:
        rows = [_target("d", NOW - timedelta(days=i + 1), 1000) for i in range(4)]
        flags = monitor.row_band_anomalies(rows + [_target("d", NOW, 4500)])
        assert len(flags) == 1 and flags[0]["rows"] == 4500 and flags[0]["column"] == "rows_parsed"
        # Fewer rows than usual is a normal rerun / incremental update, never a flag.
        assert monitor.row_band_anomalies(rows + [_target("d", NOW, 100)]) == []
        failed = monitor.row_band_anomalies(rows + [_target("d", NOW, 4500, status="failed")])
        assert failed == []

    def test_row_band_ignores_failed_priors_in_the_baseline(self) -> None:
        ok = [_target("d", NOW - timedelta(days=i + 1), 100) for i in range(3)]
        failed = [_target("d", NOW - timedelta(days=i + 4), 0, status="failed") for i in range(4)]
        flags = monitor.row_band_anomalies(ok + failed + [_target("d", NOW, 1000)])
        assert len(flags) == 1 and flags[0]["rows"] == 1000

    def test_row_band_uses_inserted_when_no_parsed_counts(self) -> None:
        def ins(at: datetime, n: int) -> dict:
            row = _target("d", at, n)
            row["rows_parsed"] = 0
            return row
        rows = [ins(NOW - timedelta(days=i + 1), 500) for i in range(4)]
        flags = monitor.row_band_anomalies(rows + [ins(NOW, 5000)])
        assert len(flags) == 1 and flags[0]["column"] == "rows_inserted"

    def test_stale_dataset_past_cadence_and_unassessed_wording(self) -> None:
        datasets = [
            {"dataset_id": "weekly_old", "refresh_cadence": "weekly", "last_success": NOW - timedelta(days=30)},
            {"dataset_id": "weekly_ok", "refresh_cadence": "weekly", "last_success": NOW - timedelta(days=2)},
            {"dataset_id": "odd", "refresh_cadence": "backfill", "last_success": NOW - timedelta(days=99)},
            {"dataset_id": "never", "refresh_cadence": "weekly", "last_success": None},
        ]
        stale, unassessed = monitor.stale_datasets(datasets, NOW)
        assert [s["name"] for s in stale] == ["weekly_old"]
        assert [u["dataset_id"] for u in unassessed] == ["odd"]

    def test_a_replaced_dataset_is_as_fresh_as_its_successor(self) -> None:
        old, new = NOW - timedelta(days=140), NOW - timedelta(days=1)
        datasets = [
            {"dataset_id": "congress.legislation", "refresh_cadence": "daily", "last_success": old},
            {"dataset_id": "congress.govinfo_billstatus", "refresh_cadence": "daily", "last_success": new},
            {"dataset_id": "openstates.legislation", "refresh_cadence": "daily", "last_success": old},
            {"dataset_id": "openstates.dump", "refresh_cadence": "monthly", "last_success": new},
        ]
        stale, _ = monitor.stale_datasets(monitor.follow_successors(datasets), NOW)
        assert [s["name"] for s in stale] == ["openstates.legislation"]

    def test_loads_that_finish_with_gaps_are_not_failures(self) -> None:
        assert {"sync-voteview", "refresh-congress"} <= monitor.PARTIAL_COMMANDS
        assert "load-legislators" not in monitor.PARTIAL_COMMANDS

    def test_freshness_and_stale_agree_on_the_unrounded_age(self) -> None:
        just_over = NOW - timedelta(days=3, hours=1)
        exactly = NOW - timedelta(days=3)
        datasets = [
            {"dataset_id": "over", "refresh_cadence": "daily", "last_success": just_over},
            {"dataset_id": "exact", "refresh_cadence": "daily", "last_success": exactly},
        ]
        stale, _ = monitor.stale_datasets(datasets, NOW)
        assert [s["name"] for s in stale] == ["over"]
        states = {d["dataset_id"]: d["state"] for d in monitor.dataset_freshness(datasets, NOW)}
        assert states == {"over": "stale", "exact": "fresh"}

    def test_status_html_escapes_values_and_shows_tables(self) -> None:
        status = {
            "generated_at": NOW.isoformat(),
            "window_days": 30,
            "anomalies": [{"kind": "repeated_failure", "name": "<bad>", "detail": "x & y", "command_id": "abc"}],
            "unassessed_cadence": [],
            "commands": [{"started_at": NOW, "command": "sync<b>", "seconds": 1.0, "exit_code": 0, "command_id": "c1"}],
            "datasets": [{"dataset_id": "d", "refresh_cadence": "weekly", "last_success": None, "age_days": None,
                          "state": "never loaded"}],
        }
        page = monitor.render_status_html(status)
        assert "<bad>" not in page and "&lt;bad&gt;" in page and "x &amp; y" in page
        assert "sync&lt;b&gt;" in page and page.startswith("<!DOCTYPE html>")
        assert "http" not in page.split("<body>")[0]  # no external assets
        assert "No anomalies" not in page

    def test_status_html_empty_state(self) -> None:
        page = monitor.render_status_html(
            {"generated_at": NOW.isoformat(), "window_days": 7, "anomalies": [], "unassessed_cadence": [],
             "commands": [], "datasets": []}
        )
        assert "No anomalies found." in page and "No datasets registered." in page

    def test_write_status_refuses_overwrite_unless_forced(self, tmp_path: Path) -> None:
        out = tmp_path / "sub" / "status.html"
        status = {"generated_at": NOW.isoformat(), "window_days": 7, "anomalies": [], "unassessed_cadence": [],
                  "commands": [], "datasets": []}
        assert monitor.write_status_html(status, out) == out
        out.write_text("first", encoding="utf-8")
        with pytest.raises(FileExistsError):
            monitor.write_status_html(status, out)
        monitor.write_status_html(status, out, force=True)
        assert out.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")

    def test_classify_unfinished_uses_pid_liveness_and_skips_mcp_servers(self) -> None:
        events = [
            {"at": "2026-12-20T00:00:00+00:00", "event": "command_started",
             "fields": {"command_id": "dead", "command": "sync-x", "pid": 111}},
            {"at": "2026-12-20T00:00:00+00:00", "event": "command_started",
             "fields": {"command_id": "live", "command": "sync-y", "pid": 222}},
            {"at": "2026-12-20T00:00:00+00:00", "event": "command_started",
             "fields": {"command_id": "old", "command": "sync-z"}},
            {"at": "2026-12-20T00:00:00+00:00", "event": "command_started",
             "fields": {"command_id": "srv", "command": "mcp-run congress", "pid": 333}},
            {"at": "2026-12-20T00:00:00+00:00", "event": "command_started",
             "fields": {"command_id": "done", "command": "sync-w", "pid": 444}},
            {"at": "2026-12-20T00:01:00+00:00", "event": "command_finished",
             "fields": {"command_id": "done", "command": "sync-w", "exit_code": 0}},
            {"at": "2026-12-20T00:00:00+00:00", "event": "command_started",
             "fields": {"command_id": "self", "command": "runs anomalies", "pid": 9}},
            {"at": "2026-12-20T00:00:00+00:00", "event": "command_started",
             "fields": {"command_id": "arch", "command": "sync-a", "pid": 555}},
        ]
        crashed, running, unverified = monitor.classify_unfinished(
            events, alive=lambda pid: {111: False, 222: True, 555: None}.get(pid), current_id="self"
        )
        assert [c["command_id"] for c in crashed] == ["dead"]
        assert crashed[0]["kind"] == "crashed_command" and "pid 111" in crashed[0]["detail"]
        assert [c["command_id"] for c in running] == ["live"]
        assert sorted(c["command_id"] for c in unverified) == ["arch", "old"]

    def test_process_alive_for_own_pid_and_invalid_pid(self) -> None:
        import os

        assert monitor.process_alive(os.getpid()) is True
        assert monitor.process_alive(-1) is None and monitor.process_alive(0) is None
        assert monitor.process_alive(2_000_000_000) is False

    def test_anomalies_text_lists_counts(self) -> None:
        report = {
            "window_days": 30,
            "generated_at": NOW.isoformat(),
            "anomalies": [
                {"kind": "slow", "detail": "x took long"},
                {"kind": "slow", "detail": "y took long"},
            ],
            "unassessed_cadence": [{"dataset_id": "d"}],
            "running_commands": [{"command": "sync-live"}],
            "unfinished_unverified": [{"command": "old"}],
        }
        text = monitor.render_anomalies_text(report)
        assert "Anomalies, last 30 days" in text and "[slow] x took long" in text and "slow=2" in text
        assert "not assess" in text and "1 commands are still running" in text
        assert "liveness unknown" in text

    def test_prune_rejects_short_retention(self) -> None:
        with pytest.raises(ValueError):
            monitor.prune_commands(None, keep_days=2)


@pytest.mark.db
class TestStored:
    @staticmethod
    @pytest.fixture(scope="class")
    def database():
        with cloned_database():
            sync_inventory()
            yield

    @staticmethod
    def _command_row(command_id: str, at: datetime, command: str = "test-cmd", seconds: float = 1.0,
                     exit_code: int = 0, error: str | None = None) -> tuple:
        return (command_id, command, "[]", at, at, seconds, exit_code, error, "Linux", "3.12")

    def test_build_status_and_anomalies_read_the_ledgers(self, database) -> None:
        recent = datetime.now(UTC) - timedelta(days=1)
        ids = [uuid.uuid4().hex[:12] for _ in range(4)]
        with connect() as conn:
            try:
                for i, cid in enumerate(ids):
                    conn.execute(
                        "INSERT INTO ingest.command_run (command_id, command, argv, started_at, finished_at, "
                        "seconds, exit_code, error, os, python) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        self._command_row(cid, recent - timedelta(hours=i), "anom-test", 5.0, 1 if i < 3 else 0, "boom"),
                    )
                conn.execute(
                    "INSERT INTO ingest.span (command_id, seq, kind, name, started_at, seconds, status) "
                    "VALUES (%s, 1, 'run', 'step', now(), 0.5, 'ok')",
                    (ids[0],),
                )
                conn.commit()
                status = monitor.build_status(conn, days=30, limit=10)
                kinds = {a["kind"] for a in status["anomalies"]}
                assert "repeated_failure" in kinds
                assert any(c["command"] == "anom-test" for c in status["commands"])
                page = monitor.render_status_html(status)
                assert "anom-test" in page
                with pytest.raises(ValueError):
                    monitor.prune_commands(conn, keep_days=1)
            finally:
                conn.execute("DELETE FROM ingest.command_run WHERE command_id = ANY(%s)", (ids,))
                conn.commit()

    def test_prune_dry_run_and_delete_cascade(self, database) -> None:
        at = datetime.now(UTC) - timedelta(days=200)
        cid_old, cid_new, cid_only = (uuid.uuid4().hex[:12] for _ in range(3))
        with connect() as conn:
            # The only complete run of its command: kept however old, or the load would look as if it never ran.
            conn.execute(
                "INSERT INTO ingest.command_run (command_id, command, argv, started_at, finished_at, "
                "seconds, exit_code, error, os, python) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (cid_only, "yearly", '["yearly"]', at, at, 1.0, 0, None, "Linux", "3.12"),
            )
            for cid, when in ((cid_old, at), (cid_new, datetime.now(UTC))):
                conn.execute(
                    "INSERT INTO ingest.command_run (command_id, command, argv, started_at, finished_at, "
                    "seconds, exit_code, error, os, python) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    self._command_row(cid, when),
                )
                conn.execute(
                    "INSERT INTO ingest.span (command_id, seq, kind, name, started_at, seconds, status) "
                    "VALUES (%s, 1, 'run', 'step', now(), 0.5, 'ok')",
                    (cid,),
                )
            conn.commit()
            try:
                preview = monitor.prune_commands(conn, keep_days=90, dry_run=True)
                assert preview["commands"] == 1 and preview["spans"] == 1 and preview["deleted_commands"] == 0
                assert conn.execute(
                    "SELECT count(*) AS n FROM ingest.command_run WHERE command_id=%s", (cid_old,)
                ).fetchone()["n"] == 1
                done = monitor.prune_commands(conn, keep_days=90)
                conn.commit()
                assert done["deleted_commands"] == 1 and done["deleted_spans"] == 1
                assert conn.execute("DELETE FROM ingest.command_run WHERE command_id=%s RETURNING 1", (cid_only,)).fetchone()
                assert conn.execute(
                    "SELECT count(*) AS n FROM ingest.span WHERE command_id=%s", (cid_old,)
                ).fetchone()["n"] == 0
                assert conn.execute(
                    "SELECT count(*) AS n FROM ingest.command_run WHERE command_id=%s", (cid_new,)
                ).fetchone()["n"] == 1
            finally:
                conn.execute("DELETE FROM ingest.command_run WHERE command_id = ANY(%s)", ([cid_old, cid_new],))
                conn.commit()
