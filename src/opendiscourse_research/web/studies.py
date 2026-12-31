"""Finds the studies in ``docs/research/`` that say which bills they are about.

A study names its bills in one line near its top, such as ``Bills: 111 HR 3590, 117 HR 5376``.
Nothing else has to be registered (see ``docs/research/README.md``).
"""

from __future__ import annotations

import re
from pathlib import Path

from ..config import PROJECT_ROOT

STUDIES = PROJECT_ROOT / "docs" / "research"
PUBLISHED = "https://github.com/cbwinslow/opendiscourse/blob/main/docs/research/"
HEAD_LINES = 12
_BILLS = re.compile(r"^Bills:\s*(.+)$", re.IGNORECASE)
_BILL = re.compile(r"(\d+)\s+([a-z]+)\s+(\d+)", re.IGNORECASE)


def studies_of_bill(congress: int, bill_type: str, bill_number: str, folder: Path = STUDIES) -> list[dict[str, str]]:
    """Title, date and address of each study that names this bill, newest first."""
    wanted = (str(congress), re.sub(r"[^a-z]", "", bill_type.lower()), bill_number.strip())
    found = []
    for study in sorted(folder.glob("[0-9]*.md"), reverse=True):
        with study.open(encoding="utf-8") as lines:
            head = [line.strip() for _, line in zip(range(HEAD_LINES), lines, strict=False)]
        named = {(c, t.lower(), n) for line in head if (m := _BILLS.match(line)) for c, t, n in _BILL.findall(m[1])}
        if wanted in named:
            title = next((line[2:] for line in head if line.startswith("# ")), study.stem)
            found.append({"title": title, "date": study.name[:10], "url": PUBLISHED + study.name})
    return found
