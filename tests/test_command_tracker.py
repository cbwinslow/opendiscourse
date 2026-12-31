"""Command center: recording, redaction, exit codes and the report."""

from __future__ import annotations

import json
import os
import subprocess
import sys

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


def _error(tmp_path, call, argv=("load",)):
    with pytest.raises(BaseException):  # noqa: B017 - whatever the command raises must come through
        ct.run_tracked(call, list(argv))
    return _events(tmp_path)[-1]["fields"].get("error")


def test_a_command_that_stops_with_gaps_stores_what_it_printed_last(tmp_path, capsys):
    import typer

    def call():
        typer.secho("\x1b[31mcounting\x1b[0m")
        print("10%\r50%\r", end="", file=sys.stderr)
        print("part 7 failed: https://x.invalid/?api_key=SECRETVALUE1234567890", file=sys.stderr)
        typer.echo("Rerun the same command for the rest.", err=True)
        raise SystemExit(2)

    error = _error(tmp_path, call)
    assert error.startswith("It printed last: Rerun the same command for the rest.\nBefore that:\ncounting\n")
    assert "part 7 failed" in error and "SECRETVALUE" not in error and "\x1b" not in error and "10%" not in error
    shown = capsys.readouterr()
    assert "counting" in shown.out and "part 7 failed" in shown.err, "the command prints as before"
    assert "write" not in vars(sys.stdout) and "write" not in vars(sys.stderr)


def test_a_printed_result_names_its_last_field_and_not_the_closing_bracket(tmp_path):
    def call():
        print(json.dumps({"complete": False, "missing": 3}, indent=2))
        raise SystemExit(2)

    assert _error(tmp_path, call).startswith('It printed last: "missing": 3\nBefore that:\n{\n')


def test_a_long_output_keeps_its_end_and_silence_stores_nothing(tmp_path):
    def loud():
        for n in range(5000):
            print(f"line {n}")
        raise SystemExit(2)

    error = _error(tmp_path, loud)
    assert error.startswith("It printed last: line 4999\n") and error.endswith("line 4998") and len(error) <= 1500
    assert _error(tmp_path, lambda: (_ for _ in ()).throw(SystemExit(2))) is None


def test_a_stored_error_always_holds_the_type_and_the_message(tmp_path):
    def database():
        raise ValueError("the column is missing " + "SELECT 1 " * 1000 + "the end")

    def deep(n=60):
        if n:
            deep(n - 1)
        raise ValueError("the file is damaged")

    long = _error(tmp_path, database)
    assert long.startswith("ValueError: the column is missing") and "the end" in long and len(long) <= 1500
    traced = _error(tmp_path, deep)
    assert traced.startswith("ValueError: the file is damaged\n") and "in deep" in traced and len(traced) <= 1500


def test_a_key_is_masked_even_where_the_kept_output_is_cut(tmp_path):
    secret = "SECRETVALUE" * 200

    def one_long_write():
        print(f"https://x.invalid/?api_key={secret}")
        raise SystemExit(2)

    def many_writes():
        sys.stdout.write("https://x.invalid/?api_key=")
        for _ in range(400):
            sys.stdout.write("SECRETVALUE")
        sys.stdout.write("\nrerun the command\n")
        raise SystemExit(2)

    assert "SECRET" not in _error(tmp_path, one_long_write)
    assert _error(tmp_path, many_writes) == "It printed last: rerun the command"


def test_someone_else_who_watches_the_output_keeps_watching(monkeypatch):
    heard = []
    monkeypatch.setattr(sys.stdout, "write", heard.append)
    hook = vars(sys.stdout)["write"]
    with ct.last_output() as outer:
        with ct.last_output() as inner:
            sys.stdout.write("one")
        sys.stdout.write("two")
    sys.stdout.write("three")
    assert (list(inner), list(outer), heard) == (["one"], ["one", "two"], ["one", "two", "three"])
    assert vars(sys.stdout)["write"] is hook


def test_the_error_behind_an_error_is_stored_too(tmp_path):
    def wrapped():
        try:
            raise OSError("name or service not known " + "x" * 3000)
        except OSError as exc:
            raise RuntimeError("Congress.gov request failed: OSError " + "y" * 3000) from exc

    def hidden():
        try:
            raise OSError("https://x.invalid/private")
        except OSError:
            raise RuntimeError("request failed") from None

    error = _error(tmp_path, wrapped)
    assert error.startswith("RuntimeError: Congress.gov request failed") and "\nCaused by OSError: name or service not known" in error and len(error) <= 1500
    assert "private" not in _error(tmp_path, hidden).split("\n")[0] and "Caused by" not in _error(tmp_path, hidden)


def test_the_keys_that_bea_and_bls_take_in_the_address_are_masked():
    from opendiscourse_research.telemetry import redact

    assert "SECRET" not in redact("HTTP 400 for https://x.invalid/data?UserID=SECRETA&registrationkey=SECRETB&year=2020")


def test_the_code_version_is_a_commit_or_the_package_version():
    assert len(ct.code_version()) >= 5


def test_asking_for_the_code_version_never_writes_to_the_git_index(tmp_path, monkeypatch):
    """Git refreshes its index during ``status`` and holds a lock meanwhile; stopped by the time limit, the lock stayed (2026-12-31)."""
    from opendiscourse_research.ingestion import base

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], check=True, capture_output=True)

    git("init")
    (tmp_path / "a.txt").write_text("a")
    git("add", "a.txt")
    git("commit", "--no-verify", "-m", "a")
    os.utime(tmp_path / "a.txt", (1, 1))  # unchanged text with another date: a plain ``git status`` would now rewrite the index
    before = (tmp_path / ".git" / "index").read_bytes()
    monkeypatch.setattr(ct, "PROJECT_ROOT", tmp_path)
    monkeypatch.delenv("OPENDISCOURSE_CODE_VERSION", raising=False)
    head = subprocess.run(["git", "-C", str(tmp_path), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    assert head.startswith(ct.code_version.__wrapped__()) and base.code_version.__wrapped__(tmp_path) == head
    assert (tmp_path / ".git" / "index").read_bytes() == before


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
