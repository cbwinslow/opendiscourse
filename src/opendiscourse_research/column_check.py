"""Warn when a publisher adds, drops or renames columns, by comparing the files already kept.

Each kept table file is put in a family (the same file for another year or a newer version). The column names of
the newest one are compared with the one before it. A file without a header row is compared by its number of columns.
Nothing is downloaded or changed.
"""

from __future__ import annotations

import csv
import gzip
import io
import re
import zipfile
from collections.abc import Iterable, Iterator
from itertools import pairwise
from pathlib import Path
from typing import Any

from psycopg import Connection

TABLES = (".csv", ".txt", ".dat", ".tsv")
_DATE = re.compile(r"(?<!\d)(?:19|20)\d{2}-?\d{2}-?\d{2}(?!\d)")
_YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
_FILES = """
SELECT dataset_id, artifact_key, artifact_version, local_path FROM ingest.artifact
WHERE local_path IS NOT NULL AND checksum_sha256 IS NOT NULL AND status <> 'failed'
  AND lower(local_path) ~ '\\.(csv|txt|dat|tsv|zip|gz)$' AND (%(dataset)s::text IS NULL OR dataset_id = %(dataset)s)
ORDER BY dataset_id, artifact_key, artifact_version
"""


def family(name: str, year: str | None = None) -> tuple[str, str]:
    """The name with its dates and year blanked out, and the year found in it."""
    plain = re.sub(r":[0-9a-f]{12}$", "", name.lower())  # a checksum some keys end with
    plain = _DATE.sub("{date}", plain)
    found = _YEAR.search(plain)
    year = found.group() if found else (year or "")
    plain = _YEAR.sub("{year}", plain)
    if year:  # Census also writes the year as two digits: cbp23co.txt
        plain = re.sub(rf"(?<!\d){year[2:]}(?!\d)", "{yy}", plain)
    return plain, year


def columns(first_line: str) -> tuple[str, ...] | int:
    """The column names of a header row, or just how many columns there are when the first row is data."""
    mark = max("|\t,", key=first_line.count)
    cells = [c.strip().strip('"').lower() for c in next(csv.reader([first_line], delimiter=mark), [])]
    named = [c for c in cells if c]
    header = len(cells) > 1 and len(named) == len(set(named)) and len(named) >= len(cells) - 1 and all(re.match(r"[a-z_%#]", c) for c in named)
    return tuple(named) if header else len(cells)


def _line(raw: Any) -> str:
    return io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace").readline(2_000_000).rstrip("\r\n")


def first_lines(path: Path) -> Iterator[tuple[str, str]]:
    """The first line of every table in a file; a zip may hold several."""
    lower = path.name.lower()
    if lower.endswith(".zip"):
        with zipfile.ZipFile(path) as archive:
            for member in archive.namelist():
                if member.lower().endswith(TABLES) and "readme" not in member.lower():
                    with archive.open(member) as raw:
                        yield member, _line(raw)
    elif lower.endswith(".gz"):
        with gzip.open(path) as raw:
            yield "", _line(raw)
    else:
        with path.open("rb") as raw:
            yield "", _line(raw)


def compare(files: Iterable[dict[str, Any]], *, history: bool = False) -> dict[str, Any]:
    """Group files into families and list every difference between a file and the one before it."""
    families: dict[tuple[str, str, str], list[tuple[str, int, str, tuple[str, ...] | int]]] = {}
    problems: list[str] = []
    checked = 0
    kept: dict[tuple[str, str], list[tuple[str, int, str, dict[str, Any]]]] = {}
    for row in files:
        key, year = family(row["artifact_key"])
        kept.setdefault((row["dataset_id"], key), []).append((year, row["artifact_version"] or 0, row["artifact_key"], row))
    wanted = []
    for group in kept.values():
        group.sort(key=lambda item: item[:3])
        wanted += group if history else group[-2:]  # opening every file ever kept takes many minutes
    for year, _, name, row in wanted:
        key, _ = family(name)
        try:
            for member, line in first_lines(Path(row["local_path"])):
                if re.match(r"\s*<(!doctype )?html", line, re.IGNORECASE):
                    raise csv.Error("this is a web page, not a table; the publisher probably refused the download")
                if not line or line[0] in "{[<":  # JSON and XML have no columns
                    continue
                part, _ = family(member, year)
                families.setdefault((row["dataset_id"], key, part), []).append((year, row["artifact_version"] or 0, row["artifact_key"], columns(line)))
                checked += 1
        except (OSError, zipfile.BadZipFile, RuntimeError, csv.Error) as exc:
            problems.append(f"{row['dataset_id']} {row['artifact_key']}: {type(exc).__name__}: {exc}")
    changes = []
    for (dataset, _, part), seen in sorted(families.items()):
        seen.sort(key=lambda item: item[:3])
        pairs = list(pairwise(seen))
        for before, after in pairs if history else pairs[-1:]:
            if before[3] == after[3]:
                continue
            old, new = before[3], after[3]
            change: dict[str, Any] = {"dataset": dataset, "file": after[2], "compared_with": before[2]}
            if part:
                change["table"] = part
            if isinstance(old, int) or isinstance(new, int):
                count = [v if isinstance(v, int) else len(v) for v in (old, new)]
                if count[0] == count[1]:
                    continue
                change["column_count"] = count
            else:
                change["added"], change["removed"] = sorted(set(new) - set(old)), sorted(set(old) - set(new))
                if not change["added"] and not change["removed"]:
                    continue  # only the order changed; loaders read by name
            changes.append(change)
    return {"tables_checked": checked, "families": len(families), "only_one_file": sum(len(s) == 1 for s in families.values()), "changes": changes, "unreadable": problems}


def check(conn: Connection, dataset: str | None = None, *, history: bool = False) -> dict[str, Any]:
    """Compare the kept files of one source, or of all of them."""
    return compare(conn.execute(_FILES, {"dataset": dataset}).fetchall(), history=history)
