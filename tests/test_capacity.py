"""The free-space rule: every large load leaves the same floor, and no load starts on an almost full disk."""

from __future__ import annotations

from collections import namedtuple
from pathlib import Path

import pytest

from opendiscourse_research import build, capacity
from opendiscourse_research.capacity import GiB, RemoteObject
from opendiscourse_research.config import settings
from opendiscourse_research.ingestion.base import IngestionRun

Usage = namedtuple("Usage", "total used free")


def _disk(monkeypatch: pytest.MonkeyPatch, total_gb: float, free_gb: float) -> None:
    monkeypatch.setattr("shutil.disk_usage", lambda _path: Usage(int(total_gb * GiB), 0, int(free_gb * GiB)))


@pytest.mark.parametrize(("total", "floor"), [(3000, 300), (2000, 300), (1000, 150), (500, 75)])
def test_the_floor_fits_the_disk(monkeypatch: pytest.MonkeyPatch, total: int, floor: int) -> None:
    monkeypatch.setattr(settings, "free_space_floor_gb", None)
    _disk(monkeypatch, total, total)
    assert capacity.free_space_floor() == floor * GiB


def test_the_setting_replaces_the_floor(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "free_space_floor_gb", 40)
    _disk(monkeypatch, 3000, 3000)
    assert capacity.free_space_floor() == 40 * GiB


def test_a_preview_keeps_the_floor_unless_told_otherwise(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(settings, "free_space_floor_gb", None)
    _disk(monkeypatch, 3000, 302)
    file = [RemoteObject("https://example.gov/a.zip", GiB)]
    refused = capacity.storage_preview(file, raw_path=tmp_path)  # 1 GB, a working copy and 1.5 GB of rows
    assert not refused["approved"]
    assert refused["reason"] == "insufficient capacity: up to 3.5 GB is needed and 300 GB must stay free, but 302 GB is free"
    assert capacity.storage_preview(file, raw_path=tmp_path, reserve_bytes=GiB)["approved"]


@pytest.mark.parametrize(("total", "free", "starts"), [(3000, 21, True), (3000, 19, False), (100, 3, True), (100, 1, False)])
def test_no_load_starts_on_an_almost_full_disk(monkeypatch: pytest.MonkeyPatch, total: int, free: int, starts: bool) -> None:
    _disk(monkeypatch, total, free)
    if starts:
        capacity.require_working_space()
        return
    monkeypatch.setattr("opendiscourse_research.ingestion.base.session", lambda: pytest.fail("the run reached the database"))
    with pytest.raises(RuntimeError, match="run the same command again"), IngestionRun("x.y", {}):
        pass


def test_build_stops_a_step_that_would_break_the_floor(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "free_space_floor_gb", 100)
    monkeypatch.setattr(build, "finished_commands", dict)
    free = iter([130.0, 118.0, 118.0])
    monkeypatch.setattr(build, "free_gb", lambda: next(free))
    ran: list[str] = []

    def step(name: str, *commands: str, **more) -> build.Step:
        return build.Step(id=name, title=name, group="g", profile="core", commands=tuple((c,) for c in commands), **more)

    outcome = build.build(
        [step("large", "first", "second", gb=30.0), step("after", "third", needs=("large",)), step("small", "fourth", gb=0.5)],
        report=lambda _line: None, wait=lambda _report: None, runner=lambda command: ran.append(command[0]) or 0,
    )
    assert ran == ["first", "fourth"]  # 15 GB fits above 107 GB once, not twice; a small step still runs
    assert "GB must stay free" in outcome.skipped["large"]
    assert outcome.skipped["after"] == "waits for large"
    assert outcome.done == ["small"]
