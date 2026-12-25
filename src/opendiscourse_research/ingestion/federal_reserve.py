"""Read the statistical releases of the Federal Reserve Board: interest rates, money, bank loans, industry, household and business debt.

The Board publishes each release as one archive of the same layout: a data file with every series and value, and a structure file that says what
each code means. Every meaning is stored beside its code, so nobody needs the structure file to read the tables.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any
from xml.etree.ElementTree import iterparse
from xml.parsers import expat

from psycopg import Connection

from ..files import DamagedFileError, Member, members

#: Every release the Board offers for download (read 2026-12-25). E2, H3 and FOR have ended.
RELEASES = frozenset({
    "CHGDEL", "CP", "DSR", "E2", "FOR", "G17", "G19", "G20", "H10", "H15", "H3", "H41", "H6", "H8", "PRATES", "SCOOS", "SLOOS", "Z1"})
_DATA = "_data.xml"
_CHUNK = 1 << 16
#: What describes a series in every release has a column of its own; ``federal_reserve_attribute`` holds the rest.
_OWN_COLUMN = ("SERIES_NAME", "FREQ", "UNIT", "UNIT_MULT", "CURRENCY")
#: Printed instead of a number where there is none; the status says why.
_FILLERS = {"-9999", "-999999"}
#: Two releases print a multiplier as a rounded binary number.
_MULTIPLIERS = {"1e+09": Decimal(1000000000), "0.00999999978": Decimal("0.01")}


class IncompleteReleaseError(RuntimeError):
    """A release is missing, or its series and values do not belong together."""


def reserve_file(name: str) -> bool:
    return name.lower().endswith(_DATA)


def _tag(name: str) -> str:
    return name.rsplit("}", 1)[-1].rsplit(":", 1)[-1]


class _Structure:
    """The meaning of the codes: for each group of series its title and the code list behind each attribute."""

    def __init__(self, member: Member) -> None:
        found = members(member.archive, lambda name: name.lower().endswith("_struct.xml"))
        if len(found) != 1:
            raise DamagedFileError(f"{member.name}: {len(found)} structure files beside it, expected one")
        self.titles: dict[str, str] = {}
        self._lists: dict[str, dict[str, str]] = {}
        self._list_of: dict[tuple[str, str], str] = {}
        with found[0].open() as raw:
            for _, node in iterparse(raw):
                kind, name = _tag(node.tag), node.get("id") or ""
                if kind == "CodeList":
                    self._lists[name] = {code.get("value") or "": self._text(code, "Description") for code in node if _tag(code.tag) == "Code"}
                elif kind == "KeyFamily":
                    self.titles[name] = self._text(node, "Name")
                    for part in node.iter():
                        concept, codes = part.get("concept") or part.get("conceptRef"), part.get("codelist")
                        if concept and codes:
                            self._list_of[name, concept] = codes

    @staticmethod
    def _text(node: Any, wanted: str) -> str:
        return " ".join(" ".join("".join(part.itertext()) for part in node if _tag(part.tag) == wanted).split())

    def meaning(self, group: str, attribute: str, code: str, where: str) -> str | None:
        """What the code stands for; None for an attribute the Board gives no list for in this group."""
        codes = self._lists.get(self._list_of.get((group, attribute), ""))
        if codes is None:
            return None
        if code not in codes:
            raise DamagedFileError(f"{where}: {attribute} {code!r} is not in the publisher's list")
        return codes[code]


def _value(text: str | None, status: str | None, where: str) -> tuple[Decimal | None, str | None]:
    """The number, or the reason for having none: ND no data, NA not available, NC not calculable."""
    if status not in ("A", "ND", "NA", "NC") or text is None:
        raise DamagedFileError(f"{where}: value {text!r} with status {status!r}")
    if status != "A":
        if text not in _FILLERS:
            raise DamagedFileError(f"{where}: status {status} beside the number {text}")
        return None, status
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise DamagedFileError(f"{where}: {text!r} is not a number") from None
    if not value.is_finite():
        raise DamagedFileError(f"{where}: {text!r} is not a number")
    return value, None


class _Reader:
    """Turns the parser's events into rows; a release of eight million values never is in memory at once."""

    def __init__(self, member: Member) -> None:
        self.name, self.release = member.name, member.name.rsplit("/", 1)[-1][: -len(_DATA)].upper()
        self.structure = _Structure(member)
        self.rows: list[tuple[int, tuple[str, tuple[Any, ...]]]] = []
        self.parser = expat.ParserCreate()
        self.parser.StartElementHandler, self.parser.EndElementHandler, self.parser.CharacterDataHandler = self._start, self._end, self._characters
        self._group = ""
        self._series: dict[str, str] = {}
        self._line = 0
        self._notes: dict[str, str] = {}
        self._text: list[str] | None = None
        self._kind = ""

    def _start(self, tag: str, attributes: dict[str, str]) -> None:
        kind = _tag(tag)
        if kind == "Obs":
            line = self.parser.CurrentLineNumber
            where = f"{self.name} line {line}"
            try:
                day = date.fromisoformat(attributes["TIME_PERIOD"])
            except (KeyError, ValueError):
                raise DamagedFileError(f"{where}: no date") from None
            value = _value(attributes.get("OBS_VALUE"), attributes.get("OBS_STATUS"), where)
            self.rows.append((line, ("federal_reserve_value", (self.release, self._series["SERIES_NAME"], day, *value))))
        elif kind == "Series":
            self._series, self._line, self._notes = attributes, self.parser.CurrentLineNumber, {}
            if missing := [name for name in _OWN_COLUMN if name not in attributes and name != "CURRENCY"]:
                raise DamagedFileError(f"{self.name} line {self._line}: a series without {', '.join(missing)}")
        elif kind == "DataSet":
            self._group = attributes.get("id", "")
            if self._group not in self.structure.titles:
                raise DamagedFileError(f"{self.name}: the group {self._group!r} is not described")
        elif kind in ("AnnotationType", "AnnotationText"):
            self._text = []

    def _characters(self, text: str) -> None:
        if self._text is not None:
            self._text.append(text)

    def _end(self, tag: str) -> None:
        kind = _tag(tag)
        if kind == "Series":
            self._describe()
        elif self._text is not None and kind in ("AnnotationType", "AnnotationText"):
            text = " ".join("".join(self._text).split())
            if kind == "AnnotationType":
                self._kind = text
            else:
                self._notes[self._kind] = text
            self._text = None

    def _describe(self) -> None:
        where, series, code = f"{self.name} line {self._line}", self._series, self._series["SERIES_NAME"]
        title = self._notes.get("Short Description")
        if not title:
            raise DamagedFileError(f"{where}: the series {code} has no description")
        multiplier = _MULTIPLIERS.get(series["UNIT_MULT"])
        if multiplier is None:
            multiplier = _value(series["UNIT_MULT"], "A", where)[0]
        currency = series.get("CURRENCY")
        described = self._notes.get("Long Description")
        self.rows.append((self._line, ("federal_reserve_series", (
            self.release, code, title, described if described != title else None, self.structure.meaning(self._group, "FREQ", series["FREQ"], where),
            self.structure.meaning(self._group, "UNIT", series["UNIT"], where) or series["UNIT"], multiplier, None if currency == "NA" else currency))))
        self.rows.append((self._line, ("federal_reserve_group", (self.release, self._group, code, self.structure.titles[self._group]))))
        for name, value in series.items():
            if name not in _OWN_COLUMN:
                self.rows.append((self._line, ("federal_reserve_attribute", (self.release, code, name, value, self.structure.meaning(self._group, name, value, where)))))


def read_reserve(member: Member, year: int) -> Iterator[tuple[int, tuple[str, tuple[Any, ...]]]]:
    """Rows of one release. ``year`` only names the edition; every file holds the whole history."""
    reader = _Reader(member)
    if reader.release not in RELEASES:
        raise DamagedFileError(f"{member.name}: not a release we know")
    with member.open() as raw:
        while True:
            chunk = raw.read(_CHUNK)
            try:
                reader.parser.Parse(chunk, not chunk)
            except expat.ExpatError as error:
                raise DamagedFileError(f"{member.name}: {error}") from None
            yield from reader.rows
            reader.rows.clear()
            if not chunk:
                return


def check_reserve(conn: Connection[Any], year: int) -> None:
    """Every release is in, every series has values and every value a series."""
    held = {row["release"] for row in conn.execute("SELECT DISTINCT release FROM fact.federal_reserve_series").fetchall()}
    if held != RELEASES:
        raise IncompleteReleaseError(f"federal_reserve {year}: missing {sorted(RELEASES - held)}, unknown {sorted(held - RELEASES)}")
    row = conn.execute(
        """WITH valued AS (SELECT DISTINCT release, series_code FROM fact.federal_reserve_value)
           SELECT count(*) FILTER (WHERE s.series_code IS NULL) AS undescribed, count(*) FILTER (WHERE v.series_code IS NULL) AS empty
           FROM valued v FULL JOIN fact.federal_reserve_series s USING (release, series_code)""").fetchone()
    assert row is not None
    if row["undescribed"] or row["empty"]:
        raise IncompleteReleaseError(f"federal_reserve {year}: {row['undescribed']} series have no description and {row['empty']} have no values")
