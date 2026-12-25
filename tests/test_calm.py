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
    assert [r.kind for r in calm.busy()] == ["backup"]


def test_overload_is_found(proc: Path) -> None:
    _pressure(proc, "io", 50)
    assert calm.busy()[0].kind == "overload" and "disks" in calm.busy()[0].text
    _pressure(proc, "memory", 10)
    _memory(proc, available=7.9, swap_free=6)
    assert [r.text.split()[0] for r in calm.busy()] == ["the", "memory", "only", "swap"]


def test_a_small_machine_needs_only_a_quarter_free(proc: Path) -> None:
    _memory(proc, available=2.1, total=8)
    assert calm.busy() == []
    _memory(proc, available=1.9, total=8)
    assert [str(r) for r in calm.busy()] == ["only 1.9 GB of memory is available"]


def test_a_system_without_these_files_counts_as_calm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(calm, "PROC", tmp_path / "none")
    assert calm.busy() == []


def test_a_script_named_in_the_settings_counts_as_a_backup(proc: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _program(proc, 11, "bash", "/srv/nightly_copy.sh")
    assert calm.busy() == []
    monkeypatch.setattr(calm.settings, "backup_scripts", "other, nightly_copy")
    assert [r.kind for r in calm.busy()] == ["backup"]


class _Clock:
    """Time that passes only while waiting."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *phases: tuple[float, str]) -> None:
        self.now, self.phases = 0.0, phases
        monkeypatch.setattr(calm.time, "monotonic", lambda: self.now)
        monkeypatch.setattr(calm.time, "sleep", self._sleep)
        monkeypatch.setattr(calm, "busy", self._busy)

    def _sleep(self, seconds: float) -> None:
        self.now += seconds

    def _busy(self) -> list[calm.Reason]:
        return next(([calm.Reason(kind, f"{kind} (at {self.now})")] for end, kind in self.phases if self.now < end), [])  # type: ignore[arg-type]


def test_the_build_never_joins_a_backup_and_outwaits_overload_for_two_hours(monkeypatch: pytest.MonkeyPatch) -> None:
    told: list[str] = []
    clock = _Clock(monkeypatch, (5 * 3600, "backup"), (6 * 3600, "overload"))
    build.wait_for_calm(told.append)
    assert clock.now == 6 * 3600 and [t.split(" (")[0].strip() for t in told] == ["waiting: backup", "waiting: overload"]
    # An hour of overload before a backup and one after it use up the two hours; the backup between does not count.
    clock = _Clock(monkeypatch, (3600, "overload"), (6 * 3600, "backup"), (99 * 3600, "overload"))
    told.clear()
    build.wait_for_calm(told.append)
    assert clock.now == 7 * 3600 and told[-1].strip() == "still overloaded after two hours, going on"


def test_a_total_limit_counts_a_backup_too(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _Clock(monkeypatch, (9999, "backup"))
    assert not calm.wait(lambda text: None, limit_seconds=90) and clock.now == 90
