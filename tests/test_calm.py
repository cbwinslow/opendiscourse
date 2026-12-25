"""The calm check: each reason to wait is found, nothing else is, and waiting ends."""

from __future__ import annotations

from pathlib import Path

import pytest

from opendiscourse_research import build, calm

GB = 1024**2  # meminfo counts in kB


@pytest.fixture
def proc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A calm 64 GB machine that runs one shell mentioning a backup without running it."""
    monkeypatch.setattr(calm, "PROC", tmp_path)
    (tmp_path / "pressure").mkdir()
    for kind in ("io", "memory"):
        _pressure(tmp_path, kind, 3)
    _memory(tmp_path)
    _program(tmp_path, 10, "/bin/bash", "-c", "pgrep pg_dump; bash restore_drill.sh")
    return tmp_path


def _pressure(proc: Path, kind: str, value: float) -> None:
    (proc / "pressure" / kind).write_text(f"some avg10=99.00 avg60=99.00 avg300={value:.2f} total=1\nfull avg10=0.00 avg60=0.00 avg300=99.00 total=1\n")


def _memory(proc: Path, available: float = 40, swap_free: float = 20, total: float = 64) -> None:
    (proc / "meminfo").write_text(
        f"MemTotal: {int(total * GB)} kB\nMemAvailable: {int(available * GB)} kB\nSwapTotal: {32 * GB} kB\nSwapFree: {int(swap_free * GB)} kB\n")


def _program(proc: Path, number: int, *words: str) -> None:
    (proc / str(number)).mkdir(exist_ok=True)
    (proc / str(number) / "cmdline").write_bytes(b"".join(w.encode() + b"\0" for w in words))


def test_a_calm_machine_gives_no_reason(proc: Path) -> None:
    assert calm.busy() == []


@pytest.mark.parametrize("words", [("/usr/lib/postgresql/17/bin/pg_dump", "-Fc"), ("pg_restore", "x"), ("bash", "scripts/ops/backup_opendiscourse.sh"),
                                   ("/bin/bash", "/srv/restore_drill_next.sh")])
def test_a_running_backup_or_restore_is_found(proc: Path, words: tuple[str, ...]) -> None:
    _program(proc, 11, *words)
    assert len(calm.busy()) == 1 and "backup or restore" in calm.busy()[0]


def test_overload_is_found(proc: Path) -> None:
    _pressure(proc, "io", 50)
    assert "disks" in calm.busy()[0]
    _pressure(proc, "memory", 10)
    _memory(proc, available=7.9, swap_free=6)
    assert [r.split()[0] for r in calm.busy()] == ["the", "memory", "only", "swap"]


def test_a_small_machine_needs_only_a_quarter_free(proc: Path) -> None:
    _memory(proc, available=2.1, total=8)
    assert calm.busy() == []
    _memory(proc, available=1.9, total=8)
    assert calm.busy() == ["only 1.9 GB of memory is available"]


def test_a_system_without_these_files_counts_as_calm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(calm, "PROC", tmp_path / "none")
    assert calm.busy() == []


def test_waiting_ends_when_calm_or_at_the_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = iter([["swap is 90% full"], ["swap is 85% full"], []])
    monkeypatch.setattr(calm, "busy", lambda: next(answers))
    said: list[str] = []
    assert calm.wait(said.append, every_seconds=0) and said == ["waiting: swap is 90% full"]
    monkeypatch.setattr(calm, "busy", lambda: ["the disks are overloaded (70%)"])
    assert not calm.wait(said.append, limit_seconds=0)
    monkeypatch.setattr(build, "CALM_LIMIT_SECONDS", 0)
    told: list[str] = []
    build.wait_for_calm(told.append)
    assert told == ["    still busy after two hours, going on"]
