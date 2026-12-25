"""Whether the machine is calm enough to start heavy work, for every caller: the build, a queue, a scheduler.

A backup, a load and a proof running together once froze the server this project was built on. So heavy work
first asks :func:`busy` and waits with :func:`wait`. This module says only whether to start now. Which job goes
first and how many run at once are for whoever starts the jobs.

Pressure, swap and running programs are read from Linux's ``/proc``. Elsewhere those are not known and count as
calm; free disk space is checked by ``capacity`` and the loaders, not here.
"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal, NamedTuple

from .config import settings

PROC = Path("/proc")
#: Percent of the last five minutes in which some program waited for the disks, or for memory.
MAX_IO_PRESSURE = 50.0
MAX_MEMORY_PRESSURE = 10.0
MAX_SWAP_USED = 80.0
MIN_MEMORY_GB = 8.0
#: On a small machine 8 GB would never be free, so a quarter of its memory is enough.
MIN_MEMORY_SHARE = 0.25
_DATABASE_COPIES = {"pg_dump", "pg_dumpall", "pg_restore", "pg_basebackup"}
_SHELLS = {"sh", "bash", "zsh", "dash"}
#: This project's own scripts that go on working between two database copies; ``BACKUP_SCRIPTS`` in .env adds others.
_SCRIPTS = ("backup_opendiscourse", "restore_drill")


class Reason(NamedTuple):
    """Why not to start now. A backup ends by itself and must not be joined; overload may be this machine's normal state."""

    kind: Literal["backup", "overload"]
    text: str

    def __str__(self) -> str:
        return self.text


def _pressure(kind: str) -> float | None:
    try:
        found = re.search(r"^some .*?avg300=([\d.]+)", (PROC / "pressure" / kind).read_text(), re.MULTILINE)
    except OSError:
        return None
    return float(found[1]) if found else None


def _memory() -> dict[str, int]:
    """Lines of ``meminfo`` in kB; empty where the system has none."""
    try:
        return {m[1]: int(m[2]) for m in re.finditer(r"^(\w+):\s+(\d+)", (PROC / "meminfo").read_text(), re.MULTILINE)}
    except OSError:
        return {}


def _backup() -> str | None:
    """The name of a running database copy or of this project's backup or restore script."""
    scripts = (*_SCRIPTS, *(name.strip() for name in settings.backup_scripts.split(",") if name.strip()))
    for folder in PROC.glob("[0-9]*"):
        try:
            words = [os.fsdecode(w) for w in (folder / "cmdline").read_bytes().split(b"\0") if w]
        except OSError:  # it ended, or belongs to someone else
            continue
        if not words:
            continue
        program = words[0].rsplit("/", 1)[-1]
        if program in _DATABASE_COPIES:
            return program
        # Only a script that is being run, not a shell whose text happens to mention one.
        if program in _SHELLS and len(words) > 1 and (script := words[1].rsplit("/", 1)[-1]).startswith(scripts):
            return script
    return None


def busy() -> list[Reason]:
    """Every reason not to start heavy work now; empty means calm."""
    reasons = []
    if backup := _backup():
        reasons.append(Reason("backup", f"a backup or restore is running ({backup})"))
    for kind, limit, text in (("io", MAX_IO_PRESSURE, "the disks are"), ("memory", MAX_MEMORY_PRESSURE, "memory is")):
        value = _pressure(kind)
        if value is not None and value >= limit:
            reasons.append(Reason("overload", f"{text} overloaded ({value:.0f}% of the last five minutes was spent waiting)"))
    memory = _memory()
    if "MemAvailable" in memory:
        wanted = min(MIN_MEMORY_GB, memory.get("MemTotal", 0) / 1024**2 * MIN_MEMORY_SHARE)
        free = memory["MemAvailable"] / 1024**2
        if free < wanted:
            reasons.append(Reason("overload", f"only {free:.1f} GB of memory is available"))
    if memory.get("SwapTotal"):
        used = 100 * (1 - memory.get("SwapFree", 0) / memory["SwapTotal"])
        if used >= MAX_SWAP_USED:
            reasons.append(Reason("overload", f"swap is {used:.0f}% full"))
    return reasons


def wait(
    report: Callable[[str], None], *, limit_seconds: float | None = None, overload_limit_seconds: float | None = None, every_seconds: float = 60.0,
) -> bool:
    """Hold until the machine is calm; False when a limit passed first. Says why it waits, once per reason.

    ``limit_seconds`` counts everything. ``overload_limit_seconds`` counts only time in which no backup or restore ran,
    so a caller that goes on after it never starts beside one.
    """
    started, overloaded = time.monotonic(), 0.0
    said: set[str] = set()
    while reasons := busy():
        backup = any(reason.kind == "backup" for reason in reasons)
        left = [] if limit_seconds is None else [limit_seconds - (time.monotonic() - started)]
        if overload_limit_seconds is not None and not backup:
            left.append(overload_limit_seconds - overloaded)
        if left and min(left) <= 0:
            return False
        for reason in reasons:
            topic = reason.text.split(" (")[0].split(" is ")[0]
            if topic not in said:
                said.add(topic)
                report(f"waiting: {reason}")
        before = time.monotonic()
        time.sleep(min([every_seconds, *left]))
        if not backup:
            overloaded += time.monotonic() - before
    return True
