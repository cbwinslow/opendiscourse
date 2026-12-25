"""Command center: recording, redaction, exit codes and the report."""

from __future__ import annotations

import json

import psycopg
import pytest

from opendiscourse_research import command_tracker as ct


@pytest.fixture(autouse=True)
def _log(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENDISCOURSE_LOG_DIR", str(tmp_path))
    # These tests exercise the log only. The span flush would write test commands into
    # whatever database happens to be configured (locally: the live command ledger).
    monkeypatch.setattr(ct.spans, "flush", lambda command: True)


def _events(tmp_path):
    return [json.loads(x) for x in (tmp_path / "opendiscourse.jsonl").read_text().splitlines()]


def test_command_name_stops_at_options():
    assert ct.command_name(["ingest", "govinfo", "--year", "2024"]) == "ingest govinfo"
    assert ct.command_name(["run-report"]) == "run-report"
    assert ct.command_name([]) == "(none)"


def test_secret_arguments_are_masked():
    out = ct.safe_argv(["load", "--api-key", "abc123", "--token=zzz", "--year", "2024"])
    assert "abc123" not in " ".join(out) and "zzz" not in " ".join(out)
    assert out[-2:] == ["--year", "2024"]


def test_success_records_start_and_finish(tmp_path):
    assert ct.run_tracked(lambda: None, ["run-report"]) == 0
    start, end = _events(tmp_path)
    assert start["event"] == "command_started" and end["event"] == "command_finished"
    assert start["fields"]["command_id"] == end["fields"]["command_id"]
    assert end["fields"]["exit_code"] == 0 and end["level"] == "info"


def test_a_question_is_not_logged_and_keeps_its_exit_code(tmp_path):
    def busy():
        raise SystemExit(2)

    with pytest.raises(SystemExit) as stop:
        ct.run_tracked(busy, ["server-calm", "--wait"])
    assert stop.value.code == 2 and not (tmp_path / "opendiscourse.jsonl").exists()


def test_system_exit_code_is_kept_and_reraised(tmp_path):
    def call():
        raise SystemExit(3)

    with pytest.raises(SystemExit):
        ct.run_tracked(call, ["bad"])
    assert _events(tmp_path)[-1]["fields"]["exit_code"] == 3


def test_exception_is_recorded_with_redacted_trace_and_reraised(tmp_path):
    def call():
        raise RuntimeError("boom api_key=SECRETVALUE1234567890")

    with pytest.raises(RuntimeError):
        ct.run_tracked(call, ["load"])
    end = _events(tmp_path)[-1]
    assert end["level"] == "error" and end["fields"]["exit_code"] == 1
    assert "RuntimeError" in end["fields"]["error"]
    assert "SECRETVALUE1234567890" not in json.dumps(end)


def test_report_summarises_failed_slow_and_unfinished(tmp_path):
    ct.run_tracked(lambda: None, ["a"])
    with pytest.raises(SystemExit):
        ct.run_tracked(lambda: (_ for _ in ()).throw(SystemExit(2)), ["b"])
    ct.emit("command_started", message="c", command_id="dead", command="c", argv=[])
    report = ct.build_report(days=1, slow_seconds=0.0)
    names = {c["command"]: c for c in report["commands"]}
    assert names["a"]["failed"] == 0 and names["b"]["failed"] == 1
    assert [r["command_id"] for r in report["unfinished"]] == ["dead"]
    assert report["failed"][0]["command"] == "b"
    assert "Started but not finished" in ct.render_text(report)


def test_report_with_no_log_is_friendly():
    assert "No commands recorded yet" in ct.render_text(ct.build_report())


def test_cli_command_report_runs(tmp_path):
    from typer.testing import CliRunner

    from opendiscourse_research.cli import app

    ct.run_tracked(lambda: None, ["run-report"])
    result = CliRunner().invoke(app, ["command-report", "--json"])
    assert result.exit_code == 0
    assert json.loads(result.output)["commands"][0]["command"] == "run-report"


def test_url_credentials_query_and_fragment_are_removed():
    out = ct.safe_argv(["storage-preview", "--url", "https://user:pw@example.invalid/data?signature=v#frag"])
    assert out[-1] == "https://example.invalid/data"


def test_unfinished_is_shown_even_when_nothing_finished():
    ct.emit("command_started", message="x", command_id="abc", command="x", argv=[])
    text = ct.render_text(ct.build_report(days=1))
    assert "No commands recorded yet" not in text and "abc" in text


def test_a_command_that_prints_its_error_and_exits_still_records_the_reason():
    import typer

    def call():
        app = typer.Typer()

        @app.command()
        def load():
            try:
                raise RuntimeError("publisher said no")
            except RuntimeError:
                raise typer.Exit(1) from None

        app([])

    with pytest.raises(SystemExit) as caught:
        call()
    assert ct.failure_reason(caught.value) == "RuntimeError: publisher said no"
    assert ct.failure_reason(SystemExit(2)) is None


def test_the_code_version_is_a_commit_or_the_package_version():
    assert len(ct.code_version()) >= 5


@pytest.mark.db
def test_an_empty_database_is_explained_in_one_line(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A loader run before ``init-db`` printed pages of SQL (2026-12-25)."""
    from db_cluster import cloned_database

    from opendiscourse_research import cli
    from opendiscourse_research.db import connect

    def loader() -> None:
        with connect() as conn:
            conn.execute("SELECT 1 FROM core.no_such_table")

    monkeypatch.setattr(cli, "app", loader)
    monkeypatch.setattr("sys.argv", ["research-db", "load-executives"])
    with cloned_database():
        with pytest.raises(psycopg.errors.UndefinedTable):  # set up, so a missing table is a real error
            ct.main()
        with connect() as conn:
            conn.execute("DROP TABLE public.alembic_version")
        with pytest.raises(SystemExit) as stopped:
            ct.main()
    assert stopped.value.code == 1 and "research-db init-db" in capsys.readouterr().err
