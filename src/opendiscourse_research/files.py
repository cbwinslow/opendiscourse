"""Open any downloaded file the same way: ZIP, gzip, CSV and fixed-width text.

Loaders ask for members or rows and never touch archive details. Everything streams, nothing is
unpacked next to the retained file, and a damaged archive fails instead of ending early.
"""

from __future__ import annotations

import csv
import gzip
import io
import shutil
import zipfile
import zlib
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import IO, Any


class DamagedFileError(ValueError):
    """A retained file that cannot be read as what its name says it is."""


class UnsupportedCompressionError(DamagedFileError):
    """A ZIP member packed with a method Python cannot open, such as Deflate64; the file itself may be fine."""


@dataclass(frozen=True)
class Member:
    """One file inside an archive, or the file itself when it is not an archive."""

    archive: Path
    name: str
    size: int | None

    @contextmanager
    def open(self) -> Iterator[IO[bytes]]:
        """Stream the member's bytes; ZIP and gzip checksums are verified when read to the end."""
        kind = _kind(self.archive)
        try:
            if kind == "zip":
                with zipfile.ZipFile(self.archive) as zipped, zipped.open(self.name) as raw:
                    yield raw
            elif kind == "gzip":
                with gzip.open(self.archive, "rb") as raw:
                    yield raw  # type: ignore[misc]
            else:
                with self.archive.open("rb") as raw:
                    yield raw
        except NotImplementedError as exc:
            raise UnsupportedCompressionError(f"{self.archive.name}: {self.name}: {exc}") from exc
        except (zipfile.BadZipFile, gzip.BadGzipFile, zlib.error, EOFError) as exc:
            raise DamagedFileError(f"{self.archive.name}: {self.name}: {exc}") from exc

    def copy_to(self, target: Path) -> Path:
        """Write the member to ``target`` for a tool that needs a real file, such as DuckDB."""
        with self.open() as raw, target.open("wb") as out:
            shutil.copyfileobj(raw, out, 1 << 20)
        return target


def _kind(path: Path) -> str:
    with path.open("rb") as raw:
        magic = raw.read(4)
    if magic[:2] == b"PK":
        return "zip"
    if magic[:2] == b"\x1f\x8b":
        return "gzip"
    if magic[:2] == b"MZ" and zipfile.is_zipfile(path):  # self-opening Windows archive around a normal ZIP
        return "zip"
    if path.suffix.lower() in (".zip", ".gz"):
        raise DamagedFileError(f"{path.name} is not a {path.suffix[1:]} file")
    return "plain"


def members(path: Path, wanted: Callable[[str], bool] | str | tuple[str, ...] = "") -> list[Member]:
    """Files in ``path`` whose name ends with ``wanted`` in any case (or satisfies it), in archive order."""
    if callable(wanted):
        keep = wanted
    else:
        endings = tuple(end.lower() for end in ((wanted,) if isinstance(wanted, str) else wanted))

        def keep(name: str) -> bool:
            return name.lower().endswith(endings)

    if _kind(path) != "zip":
        name = path.name.removesuffix(".gz")
        return [Member(path, name, None if path.suffix == ".gz" else path.stat().st_size)] if keep(name) else []
    try:
        with zipfile.ZipFile(path) as zipped:
            entries = [item for item in zipped.infolist() if not item.is_dir()]
    except zipfile.BadZipFile as exc:
        raise DamagedFileError(f"{path.name}: {exc}") from exc
    for item in entries:
        inside = PurePosixPath(item.filename.replace("\\", "/"))
        if inside.is_absolute() or ".." in inside.parts:
            raise DamagedFileError(f"{path.name}: unsafe member name {item.filename}")
    return [Member(path, item.filename, item.file_size) for item in entries if keep(item.filename)]


def combine(parts: Sequence[Member], target: Path) -> Path:
    """Write several members of one archive after each other, opening the archive once; each ends with a line break."""
    if len({part.archive for part in parts}) != 1 or _kind(parts[0].archive) != "zip":
        raise ValueError("combine needs members of one ZIP archive")
    try:
        with zipfile.ZipFile(parts[0].archive) as zipped, target.open("wb") as out:
            for part in parts:
                data = zipped.read(part.name)
                out.write(data)
                if data and not data.endswith(b"\n"):
                    out.write(b"\n")
    except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
        target.unlink(missing_ok=True)
        raise DamagedFileError(f"{parts[0].archive.name}: {exc}") from exc
    return target


def csv_header(member: Member, *, encoding: str = "utf-8-sig", delimiter: str = ",") -> list[str]:
    """Column names, refused when one is blank or repeated because values would be lost."""
    with member.open() as raw:
        header = next(csv.reader(io.TextIOWrapper(raw, encoding=encoding, newline=""), delimiter=delimiter), [])
    names = [name.strip() for name in header]
    if not names or not all(names):
        raise DamagedFileError(f"{member.name}: blank column name")
    if len(set(names)) != len(names):
        raise DamagedFileError(f"{member.name}: repeated column name")
    return names


def csv_rows(
    member: Member, *, encoding: str = "utf-8-sig", delimiter: str = ",", quoting: Any = csv.QUOTE_MINIMAL
) -> Iterator[dict[str, str]]:
    """Rows by column name; a row with too few or too many values stops the read with its line number."""
    names = csv_header(member, encoding=encoding, delimiter=delimiter)
    with member.open() as raw:
        reader = csv.reader(io.TextIOWrapper(raw, encoding=encoding, newline=""), delimiter=delimiter, quoting=quoting)
        next(reader, None)
        for row in reader:
            if not row:
                continue
            if len(row) != len(names):
                raise DamagedFileError(f"{member.name} line {reader.line_num}: {len(row)} values for {len(names)} columns")
            yield dict(zip(names, row, strict=True))


def fixed_width_rows(member: Member, layout: Sequence[tuple[str, int, int]], *, encoding: str = "latin-1") -> Iterator[dict[str, str]]:
    """Rows of a fixed-width file; ``layout`` is (name, first column counted from 1, width)."""
    needed = max(start + width - 1 for _, start, width in layout)
    with member.open() as raw:
        for number, line in enumerate(io.TextIOWrapper(raw, encoding=encoding, newline="\n"), start=1):
            text = line.rstrip("\r\n")
            if not text:
                continue
            if len(text) < needed:
                raise DamagedFileError(f"{member.name} line {number}: {len(text)} characters, expected {needed}")
            yield {name: text[start - 1 : start - 1 + width] for name, start, width in layout}


def checksum(path: Path) -> str:
    """SHA-256 of the file as stored."""
    digest = sha256()
    with path.open("rb") as raw:
        while chunk := raw.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def verify(path: Path) -> list[str]:
    """Read every member to the end so a truncated or altered archive is found before loading.

    Returns the members that could not be tested because Python lacks their compression method.
    """
    untested = []
    for member in members(path):
        try:
            with member.open() as raw:
                while raw.read(1 << 20):
                    pass
        except UnsupportedCompressionError:
            untested.append(member.name)
    return untested
