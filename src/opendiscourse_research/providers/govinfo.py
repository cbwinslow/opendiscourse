"""GovInfo bulk-data client: HTTP only (Stories 9.5 and 11.3).

Read-only, unauthenticated lookups against ``www.govinfo.gov/bulkdata`` for the
BILLSTATUS and BILLS collections: Congress (and, for BILLS, session) folders,
one HEAD per zip (size and ``Last-Modified``, which is how a refresh is detected
without downloading), the directory manifest of XML members, and — when a BILLS
zip is unpublished — the individual XML URL as a fallback. Everything is paced
and retried once on transport errors, 429 and 5xx; anything else raises
:class:`GovInfoError` so a caller never mistakes a failure for "no data".
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

import httpx

from .paced import PacedClient, Send

USER_AGENT = "opendiscourse-research/0.1 (GovInfo bulk connector; polite, resumable)"
PACE_SECONDS = 1.0
BULK_ROOT = "https://www.govinfo.gov/bulkdata"
ROOT_MANIFEST = f"{BULK_ROOT}/json/BILLSTATUS"
TYPE_MANIFEST = ROOT_MANIFEST + "/{congress}/{bill_type}"
ZIP_URL = BULK_ROOT + "/BILLSTATUS/{congress}/{bill_type}/BILLSTATUS-{congress}-{bill_type}.zip"
BILLS_ROOT_MANIFEST = f"{BULK_ROOT}/json/BILLS"
BILLS_TYPE_MANIFEST = BILLS_ROOT_MANIFEST + "/{congress}/{session}/{bill_type}"
BILLS_ZIP_URL = (
    BULK_ROOT + "/BILLS/{congress}/{session}/{bill_type}/BILLS-{congress}-{session}-{bill_type}.zip"
)
BILLS_XML_URL = BULK_ROOT + "/BILLS/{congress}/{session}/{bill_type}/{name}"
CFR_ROOT_MANIFEST = f"{BULK_ROOT}/json/CFR"
CFR_ZIP_URL = BULK_ROOT + "/CFR/{edition}/CFR-{edition}.zip"
BILL_TYPES: tuple[str, ...] = (
    "hconres",
    "hjres",
    "hr",
    "hres",
    "s",
    "sconres",
    "sjres",
    "sres",
)
# BILLSTATUS-118hr184.xml -> (118, "hr", 184). Backtracking resolves hr/hres, s/sres.
MEMBER_NAME = re.compile(
    r"^BILLSTATUS-(\d+)(hconres|hjres|hr|hres|s|sconres|sjres|sres)(\d+)\.xml$"
)
# BILLS-119hr23ih.xml -> (119, "hr", 23, "ih"). Version code is the filename suffix.
BILLS_MEMBER_NAME = re.compile(
    r"^BILLS-(\d+)(hconres|hjres|hr|hres|s|sconres|sjres|sres)(\d+)([a-z][a-z0-9]*)\.xml$",
    re.IGNORECASE,
)


class GovInfoError(RuntimeError):
    """A GovInfo lookup failed or returned something unusable."""


class GovInfoNotFound(GovInfoError):
    """GovInfo answered 404: the object is not published (yet)."""


def _error(message: str, status: int | None) -> GovInfoError:
    return (GovInfoNotFound if status == 404 else GovInfoError)(message)


@dataclass(frozen=True)
class RemoteZip:
    """What GovInfo says about one bulk zip (or fallback XML), without downloading it."""

    congress: int
    bill_type: str
    url: str
    size: int
    last_modified: str
    session: int | None = None


def _default_send(method: str, url: str) -> httpx.Response:
    """One request with the project's User-Agent; the manifests need a JSON Accept."""
    headers = {"User-Agent": USER_AGENT}
    if "/bulkdata/json/" in url:
        headers["Accept"] = "application/json"
    return httpx.request(method, url, headers=headers, timeout=60, follow_redirects=True)


def member_identity(name: str) -> tuple[int, str, int] | None:
    """Parse ``BILLSTATUS-<congress><type><number>.xml``; None for anything else."""
    match = MEMBER_NAME.match(name)
    return (int(match.group(1)), match.group(2), int(match.group(3))) if match else None


def bills_member_identity(name: str) -> tuple[int, str, int, str] | None:
    """Parse ``BILLS-<congress><type><number><version>.xml``; None for anything else.

    ``name`` may be a zip path; only the basename is matched. Version code is the
    filename suffix (``ih``, ``eh``, ``rh``, ``pcs``, …), not a mapping from ``bill-stage``.
    """
    match = BILLS_MEMBER_NAME.match(PurePosixPath(name).name)
    if not match:
        return None
    return (int(match.group(1)), match.group(2).lower(), int(match.group(3)), match.group(4).lower())


class GovInfoBulk:
    """Paced, retrying client shared by the BILLSTATUS and BILLS collections."""

    def __init__(
        self,
        send: Send = _default_send,
        pace_seconds: float = PACE_SECONDS,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = PacedClient(send, pace_seconds, sleep, _error)

    def _request(self, method: str, url: str) -> httpx.Response:
        return self._client.request(method, url)

    def _congresses(self, root_url: str) -> list[int]:
        """Numeric folder names in a collection root manifest, ascending."""
        try:
            files = self._request("GET", root_url).json()["files"]
            found = sorted(
                int(item["name"])
                for item in files
                if item.get("folder") and str(item.get("name", "")).isdigit()
            )
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise GovInfoError(f"{root_url}: unreadable manifest ({exc})") from exc
        if not found:
            raise GovInfoError(f"{root_url}: no Congress folders listed")
        return found

    def _numeric_folders(self, url: str) -> list[int]:
        """Numeric child folders of one manifest URL, ascending. Empty is allowed."""
        try:
            files = self._request("GET", url).json()["files"]
            return sorted(
                int(item["name"])
                for item in files
                if item.get("folder") and str(item.get("name", "")).isdigit()
            )
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise GovInfoError(f"{url}: unreadable manifest ({exc})") from exc

    def _head_zip(
        self,
        url: str,
        congress: int,
        bill_type: str,
        session: int | None = None,
    ) -> RemoteZip:
        """Size and ``Last-Modified`` of one object. Unknown size fails closed."""
        headers = self._request("HEAD", url).headers
        length, modified = headers.get("content-length", ""), headers.get("last-modified")
        if not length.isdigit() or int(length) == 0 or not modified:
            raise GovInfoError(
                f"{url}: the server gave no usable size or Last-Modified "
                f"(content-length={length!r}, last-modified={modified!r})"
            )
        return RemoteZip(congress, bill_type, url, int(length), modified, session)

    def _manifest_xml(self, url: str) -> frozenset[str]:
        """Every XML file name GovInfo lists at one directory URL."""
        try:
            files = self._request("GET", url).json()["files"]
            names = frozenset(
                item["name"] for item in files if item.get("name", "").endswith(".xml")
            )
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise GovInfoError(f"{url}: unreadable manifest ({exc})") from exc
        if not names:  # a degraded 200 must never become an authoritative zero
            raise GovInfoError(f"{url}: manifest lists no XML files")
        return names


class GovInfoBillStatus(GovInfoBulk):
    """Paced, retrying client for the GovInfo BILLSTATUS bulk-data service."""

    def congresses(self) -> list[int]:
        """Congress folders listed in the BILLSTATUS root manifest, ascending."""
        return self._congresses(ROOT_MANIFEST)

    def zip_info(self, congress: int, bill_type: str) -> RemoteZip:
        """Size and ``Last-Modified`` of one zip. Unknown size fails closed."""
        return self._head_zip(ZIP_URL.format(congress=congress, bill_type=bill_type), congress, bill_type)

    def manifest_xml(self, congress: int, bill_type: str) -> frozenset[str]:
        """Every XML file name GovInfo lists for one Congress and bill type."""
        return self._manifest_xml(TYPE_MANIFEST.format(congress=congress, bill_type=bill_type))


class GovInfoBills(GovInfoBulk):
    """Paced, retrying client for the GovInfo BILLS (bill text) bulk-data service."""

    def congresses(self) -> list[int]:
        """Congress folders listed in the BILLS root manifest, ascending.

        Non-numeric folders (``resources``, ``uslm``) are ignored; they are not data.
        """
        return self._congresses(BILLS_ROOT_MANIFEST)

    def sessions(self, congress: int) -> list[int]:
        """Session folders GovInfo lists for one Congress, ascending."""
        url = f"{BILLS_ROOT_MANIFEST}/{congress}"
        found = self._numeric_folders(url)
        if not found:
            raise GovInfoNotFound(f"{url}: no session folders listed")
        return found

    def zip_info(self, congress: int, session: int, bill_type: str) -> RemoteZip:
        """Size and ``Last-Modified`` of one Congress × session × type zip."""
        url = BILLS_ZIP_URL.format(congress=congress, session=session, bill_type=bill_type)
        return self._head_zip(url, congress, bill_type, session)

    def xml_info(self, congress: int, session: int, bill_type: str, name: str) -> RemoteZip:
        """Size and ``Last-Modified`` of one XML member (fallback when the zip is missing)."""
        url = BILLS_XML_URL.format(
            congress=congress, session=session, bill_type=bill_type, name=PurePosixPath(name).name
        )
        return self._head_zip(url, congress, bill_type, session)

    def manifest_xml(self, congress: int, session: int, bill_type: str) -> frozenset[str]:
        """Every XML file name GovInfo lists for one Congress, session and bill type."""
        return self._manifest_xml(
            BILLS_TYPE_MANIFEST.format(congress=congress, session=session, bill_type=bill_type)
        )


class GovInfoCfr(GovInfoBulk):
    """The yearly editions of the Code of Federal Regulations, one zip each."""

    def editions(self) -> list[int]:
        """The years GovInfo lists, ascending."""
        return self._congresses(CFR_ROOT_MANIFEST)

    def zip_info(self, edition: int) -> RemoteZip:
        """Size and ``Last-Modified`` of one edition; the newest one grows as volumes are printed."""
        return self._head_zip(CFR_ZIP_URL.format(edition=edition), edition, "cfr")

    def volumes(self, edition: int) -> frozenset[str]:
        """The volume files GovInfo lists title by title, to compare with what the zip holds."""
        try:
            files = self._request("GET", f"{CFR_ROOT_MANIFEST}/{edition}").json()["files"]
            titles = [item["name"] for item in files if item.get("folder") and str(item["name"]).startswith("title-")]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise GovInfoError(f"CFR {edition}: unreadable manifest ({exc})") from exc
        if not titles:
            raise GovInfoError(f"CFR {edition}: no titles listed")
        return frozenset().union(*(self._manifest_xml(f"{CFR_ROOT_MANIFEST}/{edition}/{title}") for title in titles))


@dataclass(frozen=True)
class LawPackage:
    """One file of laws: a volume of the Statutes at Large, or the public or private laws of one Congress. ``pictures`` are its scanned images."""

    name: str
    url: str
    size: int
    last_modified: str
    volume: int | None = None
    congress: int | None = None
    pictures: tuple[str, int] | None = None


class GovInfoLaws(GovInfoBulk):
    """The Statutes at Large (all volumes) and the laws of recent Congresses that are not bound yet."""

    def _files(self, path: str) -> list[dict[str, Any]]:
        url = f"{BULK_ROOT}/json/{path}"
        try:
            files = self._request("GET", url).json()["files"]
            return [{"name": item["name"], "folder": bool(item["folder"]), "link": item["link"], "size": item.get("size"), "modified": item["formattedLastModifiedTime"]} for item in files]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise GovInfoError(f"{url}: unreadable manifest ({exc})") from exc

    def _package(self, files: list[dict[str, Any]], name: str, **place: int) -> LawPackage:
        item = next((one for one in files if one["name"] == name), None)
        if item is None or not item["size"]:
            raise GovInfoError(f"{name} is not listed with a size")
        pictures = next(((one["link"], int(one["size"])) for one in files if one["name"].endswith("-graphics.zip") and one["size"]), None)
        return LawPackage(name.rsplit(".", 1)[0], item["link"], int(item["size"]), item["modified"], pictures=pictures, **place)

    def volumes(self) -> list[int]:
        """Volumes of the Statutes at Large, ascending."""
        return self._congresses(f"{BULK_ROOT}/json/STATUTE")

    def volume(self, number: int) -> LawPackage:
        """The file of one volume."""
        return self._package(self._files(f"STATUTE/{number}"), f"STATUTE-{number}.xml", volume=number)

    def congresses(self) -> list[int]:
        """Congresses with single public laws, ascending."""
        return self._congresses(f"{BULK_ROOT}/json/PLAW")

    def congress(self, number: int) -> list[LawPackage]:
        """The zip of the public laws of one Congress and, where there are any, of its private laws."""
        kinds = [item["name"] for item in self._files(f"PLAW/{number}") if item["folder"]]
        return [self._package(self._files(f"PLAW/{number}/{kind}"), f"PLAW-{number}-{kind}.zip", congress=number) for kind in kinds]
