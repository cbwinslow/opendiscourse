"""Open any downloaded file the same way: ZIP, gzip, CSV and fixed-width text.

Loaders ask for members or rows and never touch archive details. Everything streams, nothing is
unpacked next to the retained file, and a damaged archive fails instead of ending early.
"""

from __future__ import annotations

import csv
import gzip
import io
import re
import shutil
import tarfile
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
        if ".." in inside.parts:  # a leading "/" is harmless, since nothing is unpacked by name (the Census Bureau writes "/README")
            raise DamagedFileError(f"{path.name}: unsafe member name {item.filename}")
    return [Member(path, item.filename, item.file_size) for item in entries if keep(item.filename)]


class _Window(io.RawIOBase):
    """Part of a file as a file of its own: an archive kept uncompressed inside another one opens without unpacking it."""

    def __init__(self, path: Path, start: int, size: int) -> None:
        self._file, self._start, self._size, self._at = path.open("rb"), start, size, 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._at

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        self._at = offset + {io.SEEK_SET: 0, io.SEEK_CUR: self._at, io.SEEK_END: self._size}[whence]
        return self._at

    def readinto(self, buffer: Any) -> int:
        self._file.seek(self._start + self._at)
        data = self._file.read(max(0, min(len(buffer), self._size - self._at)))
        buffer[: len(data)] = data
        self._at += len(data)
        return len(data)

    def close(self) -> None:
        self._file.close()
        super().close()


#: The checksum that ``retained_path`` puts into the name of a kept file.
_RETAINED = re.compile(r"\.[0-9a-f]{64}(?=\.[^.]+$|$)")
_IN_MEMORY = 1 << 20


class Package:
    """The files of one or more archives as one flat set, however they are packed.

    Takes ZIP, tar and tar.gz, ZIP files inside a ZIP or tar, and plain files. Files are known by their last name; the same name in two
    archives means two pieces, in the order of the archives. Only what cannot be read in place goes to ``work``: a tar.gz is
    packed again as a ZIP, and a large inner ZIP that was compressed a second time is taken out. Small inner ZIPs, of which
    there can be thousands, are held in memory.
    """

    def __init__(self, archives: Sequence[Path], work: Path) -> None:
        self._work = work
        self._open: list[zipfile.ZipFile] = []
        self._pieces: dict[str, list[tuple[zipfile.ZipFile, zipfile.ZipInfo] | tuple[Path, None]]] = {}
        try:
            for number, archive in enumerate(archives):
                self._add(archive, number)
        except (zipfile.BadZipFile, tarfile.TarError, zlib.error, EOFError) as exc:
            self.close()
            raise DamagedFileError(f"{archive.name}: {exc}") from exc
        except BaseException:
            self.close()
            raise

    def __iter__(self) -> Iterator[str]:
        return iter(self._pieces)

    def close(self) -> None:
        """Close every archive; the working files belong to the caller's folder."""
        for one in self._open:
            one.close()
            if isinstance(one.fp, io.IOBase):
                one.fp.close()

    def count(self, name: str) -> int:
        """In how many places the package holds a file of this name."""
        return len(self._pieces.get(name, ()))

    def pieces(self, name: str) -> list[bytes]:
        """The content of every file with this name; ZIP checksums are verified."""
        try:
            return [source.read_bytes() if isinstance(source, Path) else source.read(entry) for source, entry in self._pieces[name]]  # type: ignore[arg-type]
        except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
            raise DamagedFileError(f"{name}: {exc}") from exc

    def combine(self, names: Sequence[str], target: Path) -> Path:
        """Write files after each other, each ending with a line break."""
        with target.open("wb") as out:
            for name in names:
                for data in self.pieces(name):
                    out.write(data)
                    if data and not data.endswith(b"\n"):
                        out.write(b"\n")
        return target

    def _add(self, archive: Path, number: int) -> None:
        with archive.open("rb") as raw:
            head = raw.read(262)
        if head[257:262] == b"ustar":  # before asking for a ZIP: a tar that ends with one looks like a ZIP from behind
            end = 0
            with tarfile.open(archive, "r:") as tar:
                for item in tar:
                    if item.isfile():
                        if not item.name.lower().endswith(".zip"):
                            raise DamagedFileError(f"{archive.name}: a plain tar of {item.name} is not supported")
                        self._zip(_Window(archive, item.offset_data, item.size), archive.name)
                        end = item.offset_data + item.size
            if archive.stat().st_size < -(-end // 512) * 512 + 1024:  # a complete tar ends with two empty blocks
                raise DamagedFileError(f"{archive.name}: the end of the archive is missing")
        elif head[:2] == b"\x1f\x8b":
            self._zip(self._repack(archive, number), archive.name)
        elif head[:2] == b"PK" or archive.suffix.lower() == ".zip":
            self._zip(archive, archive.name)
        else:
            self._pieces.setdefault(_RETAINED.sub("", archive.name), []).append((archive, None))

    def _zip(self, source: Any, label: str) -> None:
        zipped = zipfile.ZipFile(io.BufferedReader(source, 1 << 16) if isinstance(source, _Window) else source)
        self._open.append(zipped)
        if any(item.header_offset < 0 for item in zipped.infolist()) or min((item.header_offset for item in zipped.infolist()), default=0) != 0:
            raise DamagedFileError(f"{label}: only the end of an archive, or one inside a file that was cut short")
        for item in zipped.infolist():
            if item.is_dir():
                continue
            name = PurePosixPath(item.filename.replace("\\", "/")).name
            if not name.lower().endswith(".zip"):
                self._pieces.setdefault(name, []).append((zipped, item))
            elif item.file_size <= _IN_MEMORY:
                self._zip(io.BytesIO(zipped.read(item)), f"{label}/{name}")
            elif isinstance(source, Path) and item.compress_type == zipfile.ZIP_STORED:
                with source.open("rb") as raw:  # the local header repeats the name and may carry other extra fields
                    raw.seek(item.header_offset + 26)
                    lengths = raw.read(4)
                start = item.header_offset + 30 + int.from_bytes(lengths[:2], "little") + int.from_bytes(lengths[2:], "little")
                self._zip(_Window(source, start, item.file_size), f"{label}/{name}")
            else:
                inner = self._work / f"inner-{len(self._open)}.zip"
                with zipped.open(item) as raw_member, inner.open("wb") as out:
                    shutil.copyfileobj(raw_member, out, 1 << 20)
                self._zip(inner, f"{label}/{name}")

    def _repack(self, archive: Path, number: int) -> Path:
        """A tar.gz can only be read from front to back, so its files go into a quickly packed ZIP.

        The gzip layer is opened here and read to its very end: ``tarfile`` alone takes a file that was cut short for a complete one.
        """
        target = self._work / f"repacked-{number}.zip"
        with gzip.open(archive, "rb") as raw, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as out:
            with tarfile.open(fileobj=raw, mode="r|") as tar:
                for item in tar:
                    if item.isfile() and (content := tar.extractfile(item)) is not None:
                        with content, out.open(PurePosixPath(item.name).name, "w", force_zip64=True) as member:
                            shutil.copyfileobj(content, member, 1 << 20)
            while raw.read(1 << 20):  # the checksum stands at the end
                pass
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
