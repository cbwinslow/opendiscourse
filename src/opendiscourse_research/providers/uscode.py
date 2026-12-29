"""Where the U.S. Code can be had: releases of the Law Revision Counsel (uscode.house.gov) and yearly editions (GovInfo). HTTP only.

GovInfo offers each title as a page of text, its appendix (court rules, reorganization plans) as another, and both in a zip that also holds a
PDF of every section. The pages are taken. Their names, sizes and checksums come from GovInfo's own preservation record (PREMIS), because the server
states no length. The record is wrong for every appendix and does not name all text, so there the list inside the zip decides; reading it takes a few
small requests, not the whole zip. Where the zip has no page of a whole title, or a broken one, its pieces (chapters, sets of rules) are taken instead.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from xml.etree import ElementTree

import httpx

from .govinfo import PACE_SECONDS, USER_AGENT, GovInfoBulk, GovInfoError, _error
from .paced import PacedClient

OLRC_ROOT = "https://uscode.house.gov"
RELEASE_ZIP = OLRC_ROOT + "/download/releasepoints/us/pl/{congress}/{law}/xml_uscAll@{congress}-{law}.zip"
SITEMAP = "https://www.govinfo.gov/sitemap/USCODE_{year}_sitemap.xml"
PREMIS = "https://www.govinfo.gov/metadata/pkg/{name}/premis.xml"
PAGE = "https://www.govinfo.gov/content/pkg/{name}/html/{file}"
PACKAGE = "https://www.govinfo.gov/content/pkg/{name}.zip"
FIRST_YEAR = 1994
_ZIP = re.compile(r'href="[^"]*xml_uscAll@(\d+)-(\w+)\.zip"')
_THROUGH = re.compile(r"current through Public Law (\d+)-(\d+)\s*\(([A-Z][a-z]+ \d{1,2}, \d{4})\)")
_PRIOR = re.compile(r'href="download/(\d+)-(\w+)\.html"[^>]*>\s*Public Law [^(<]*\(([A-Z][a-z]+ \d{1,2}, \d{4})\)')


@dataclass(frozen=True)
class Release:
    """The Code as it stood after one public law. ``law`` can name laws that are not in it yet, such as ``162not155``."""

    congress: int
    law: str
    as_of: date

    @property
    def name(self) -> str:
        return f"{self.congress}-{self.law}"

    @property
    def url(self) -> str:
        return RELEASE_ZIP.format(congress=self.congress, law=self.law)


@dataclass(frozen=True)
class RemoteFile:
    url: str
    size: int
    sha256: str | None = None
    crc32: int | None = None
    last_modified: str | None = None


@dataclass(frozen=True)
class Pages:
    """The text of one title and, where it has one, its appendix, by file name. ``only_pdf`` names the parts without text."""

    text: dict[str, RemoteFile]
    only_pdf: tuple[str, ...] = ()


def _ranged(url: str, first: int, last: int) -> httpx.Response:
    return httpx.get(url, headers={"User-Agent": USER_AGENT, "Range": f"bytes={first}-{last}"}, timeout=120, follow_redirects=True)


class _RemoteBytes(io.RawIOBase):
    """A file on a server, read piece by piece. A server that sends the whole file instead is refused."""

    def __init__(self, url: str, get: Callable[[int, int], httpx.Response]) -> None:
        self._url, self._get, self._at, self._size = url, get, 0, 0
        self._piece(0, 0)

    def _piece(self, first: int, last: int) -> bytes:
        response = self._get(first, last)
        total = re.fullmatch(rf"bytes {first}-{last}/(\d+)", response.headers.get("content-range", ""))
        if response.status_code != 206 or not total or len(response.content) != last - first + 1:
            raise GovInfoError(f"{self._url}: the server did not send bytes {first} to {last}")
        self._size = int(total[1])
        return response.content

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
        size = min(len(buffer), self._size - self._at)
        if size <= 0:
            return 0
        buffer[:size] = self._piece(self._at, self._at + size - 1)
        self._at += size
        return size


def _pieces(part: str, stated: int | None, held: dict[str, RemoteFile]) -> dict[str, RemoteFile]:
    """The text of one title or appendix: its page, or its largest pieces when there is no page or it holds less than half of what the publisher states."""
    whole = held.get(part)
    if whole and (stated is None or whole.size * 2 > stated):
        return {part: whole}
    mine = [name for name in held if name.startswith(f"{part}-") and not (name.startswith(f"{part}-app") and not name.startswith(f"{part}-appendix"))]
    body = [name for name in mine if not name.endswith(("-toc", "-front"))]
    top = [name for name in body if not any(re.match(rf"{re.escape(other)}-(?!dup\d+(-|$))", name) for other in body)]  # "-dup2" is a second piece of that name
    return {name: held[name] for name in [part, f"{part}-front", f"{part}-toc", *top] if name in held}


def _day(text: str) -> date:
    return datetime.strptime(text, "%B %d, %Y").replace(tzinfo=UTC).date()


class UsCode(GovInfoBulk):
    """Lists of what both publishers offer. A page that cannot be read raises; it is never taken for an empty list."""

    def __init__(self, *args: Any, ranged: Callable[[str, int, int], httpx.Response] = _ranged, pace_seconds: float = PACE_SECONDS, **options: Any) -> None:
        super().__init__(*args, pace_seconds=pace_seconds, **options)
        self._ranged, self._pace = ranged, pace_seconds

    def releases(self) -> list[Release]:
        """The current release and the earlier ones still offered, newest first."""
        page = self._request("GET", f"{OLRC_ROOT}/download.html").text
        now, through = _ZIP.search(page), _THROUGH.search(page)
        if not now or not through or not now[2].startswith(through[2]) or now[1] != through[1]:
            raise GovInfoError(f"{OLRC_ROOT}/download.html: the current release and its date were not found")
        found = [Release(int(now[1]), now[2], _day(through[3]))]
        prior = [Release(int(congress), law, _day(day)) for congress, law, day in _PRIOR.findall(self._request("GET", f"{OLRC_ROOT}/priorreleasepoints.html").text)]
        if not prior:
            raise GovInfoError(f"{OLRC_ROOT}/priorreleasepoints.html: no earlier release was found")
        return found + [one for one in prior if one.name != found[0].name]

    def release_zip(self, release: Release) -> RemoteFile:
        one = self._head_zip(release.url, release.congress, "usc")
        return RemoteFile(one.url, one.size, None, one.last_modified)

    def titles(self, year: int) -> dict[str, str]:
        """Title files of one yearly edition and when each was last changed. Raises ``GovInfoNotFound`` for a year without an edition."""
        url = SITEMAP.format(year=year)
        try:
            root = ElementTree.fromstring(self._request("GET", url).content)
        except ElementTree.ParseError as exc:
            raise GovInfoError(f"{url}: unreadable list ({exc})") from exc
        found = {(place.findtext("{*}loc") or "").rsplit("/", 1)[-1]: place.findtext("{*}lastmod") or "" for place in root.iterfind("{*}url")}
        if not found or not all(re.fullmatch(rf"USCODE-{year}-title\w+", name) for name in found):
            raise GovInfoError(f"{url}: not a list of titles")
        return found

    def zipped(self, name: str) -> dict[str, RemoteFile]:
        """Every page of text in the zip of one title, with its size and CRC-32, read from the list at the end of the zip."""
        url = PACKAGE.format(name=name)

        def get(first: int, last: int) -> httpx.Response:
            return PacedClient(lambda _method, address: self._ranged(address, first, last), self._pace, error=_error).request("GET", url)

        try:
            with zipfile.ZipFile(io.BufferedReader(_RemoteBytes(url, get), 1 << 20)) as archive:
                found = {one.filename.rsplit("/", 1)[-1]: one for one in archive.infolist()}
        except zipfile.BadZipFile as exc:
            raise GovInfoError(f"{url}: unreadable list ({exc})") from exc
        return {file.removesuffix(".htm"): RemoteFile(PAGE.format(name=name, file=file), one.file_size, None, one.CRC) for file, one in found.items() if file.endswith(".htm")}

    def pages(self, name: str) -> Pages:
        """Every file of text of one title. A part without text is named in ``only_pdf``; the record lists some PDFs without a name (``-unnamed``)."""
        url = PREMIS.format(name=name)
        try:
            root = ElementTree.fromstring(self._request("GET", url).content)
        except ElementTree.ParseError as exc:
            raise GovInfoError(f"{url}: unreadable record ({exc})") from exc
        files = {one.findtext("{*}originalName") or "": one for one in root.iterfind(".//{*}object")}
        nameless = re.sub(r"title\w+$", "title-app", name)  # six appendices are named without their title
        stated: dict[str, RemoteFile] = {}
        for file, one in files.items():
            if not file.endswith(".htm"):
                continue
            size, digest, part = one.findtext(".//{*}size") or "", one.findtext(".//{*}messageDigest") or "", file.removesuffix(".htm")
            if not size.isdigit() or not re.fullmatch(r"[0-9a-fA-F]{64}", digest) or part not in (name, f"{name}-app", nameless):
                raise GovInfoError(f"{url}: no size or SHA-256 for {file}, or not a page of this title")
            stated[part] = RemoteFile(PAGE.format(name=name, file=file), int(size), digest.lower())
        prints = {file.removesuffix(".pdf") or f"{name}-unnamed" for file in files if file.endswith(".pdf")}
        if name not in stated and name not in prints:
            raise GovInfoError(f"{url}: names neither a page nor a PDF of the title")
        text, only_pdf = {name: stated[name]} if name in stated else {}, []
        if others := sorted((stated.keys() | prints) - text.keys()):
            held = self.zipped(name)
            for part in others:
                found = _pieces(part, stated[part].size if part in stated else None, held)
                if not found and part in stated:
                    raise GovInfoError(f"{url}: names {part}.htm, but the zip has no text of it")
                text |= {one.replace(nameless, f"{name}-app", 1): remote for one, remote in found.items()}
                only_pdf += [] if found else [part]
        return Pages(text, tuple(only_pdf))
