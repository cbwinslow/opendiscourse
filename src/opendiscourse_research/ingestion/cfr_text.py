"""Read one volume of the Code of Federal Regulations (GovInfo XML) into units of text, losing nothing silently.

A unit is a section, an appendix, or the heading and notes of a part, subpart or chapter. The markup is not strict: sections stand inside
other sections, and Title 3 is a row of loose paragraphs. So the file is walked in reading order and every piece of text goes to the innermost
unit that is open. Contents pages, indexes and running heads are left out, and how much each held is counted.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from xml.etree import ElementTree

UNITS = {"SECTION": "section", "APPENDIX": "appendix", "PART": "part", "SUBPART": "subpart", "SUBJGRP": "group", "CHAPTER": "chapter", "SUBCHAP": "subchapter", "SUBTITLE": "subtitle"}
#: In Title 3 these open a presidential document, and the paragraphs after them belong to it.
DOCUMENTS = frozenset({"PROC", "EXEC", "EXECORDS", "DETERM", "PRNOTICE", "PRMEMO", "PRORDER", "OTHERPRES"})
#: Contents pages, indexes and lists of the volume, and what is printed at the edge of each page.
LEFT_OUT = frozenset({"FMTR", "BMTR", "CONTENTS", "TOC", "LRH", "RRH", "EAR", "SUBCHIND", "CHAPINDX", "FAIDS", "ALPHLIST", "LSA", "TOCTAC", "REDES", "INCORP", "EXPLA", "THISTITL"})
BLOCKS = frozenset({"P", "FP", "HD", "ROW", "EXTRACT", "NOTE", "EXAMPLE", "GPOTABLE", "TTITLE", "TNOTE", "FTNT", "MATH", "GPH", "LI", "STARS", "EDNOTE", "EFFDNOT", "EFFDNOTP", "CROSSREF", "CITA", "APPRO", "SECAUTH", "PARAUTH"})
NAME = re.compile(r"CFR-(\d{4})-title(\d+)-vol(\d+)\.xml$", re.IGNORECASE)
_PART_HEADING = re.compile(r"^PARTS?\s*(\d+[A-Za-z]*(?:[-–]\d+[A-Za-z]*)?)", re.IGNORECASE)
_NUMBER_PART = re.compile(r"^(?:[A-Z]+ )?(\d+[A-Za-z]*(?:-\d+[A-Za-z]*)?)\.")
#: Some sections have an empty number and print it in their heading: ``§ 3.1705 Burial allowance``.
_NUMBER_IN_HEADING = re.compile(r"^§?\s*(\d+[A-Za-z]*\.\d+[A-Za-z0-9-]*)\s+(?=\S)")
_SPACE = re.compile(r"[^\S\n]+")


@dataclass
class Unit:
    """One piece of the Code in reading order."""

    kind: str
    part: str | None = None
    number: str | None = None
    heading: str = ""
    authority: str = ""
    source_note: str = ""
    reserved: bool = False
    pieces: list[str] = field(default_factory=list)

    @property
    def body(self) -> str:
        lines = (_SPACE.sub(" ", line).strip(" |") for line in "".join(self.pieces).split("\n"))
        return "\n".join(line for line in lines if line)


@dataclass
class Volume:
    """What one file holds; ``characters`` counts all its text without blanks, ``left_out`` what no unit received, by element."""

    amended: str | None
    revised: str | None
    units: list[Unit]
    characters: int
    kept: int
    left_out: Counter[str]


def _size(text: str | None) -> int:
    return len("".join((text or "").split()))


def _all(element: ElementTree.Element) -> str:
    return " ".join("".join(element.itertext()).split())


def clean_number(printed: str) -> str:
    """``§ 1.100`` as ``1.100``; a range keeps both ends."""
    return " ".join(printed.replace("§", " ").replace("\u2009", " ").split()).rstrip(".")


def part_of(number: str | None) -> str | None:
    """The part a section number names: ``1.100`` is of part 1, ``101-9.4`` of part 101-9."""
    match = _NUMBER_PART.match(number or "")
    return match[1] if match else None


class _Reader:
    def __init__(self) -> None:
        self.units: list[Unit] = [Unit("other")]
        self.left_out: Counter[str] = Counter()
        self.kept = 0
        self.loose = self.units[0]

    def _put(self, unit: Unit, text: str | None) -> None:
        if text:
            self.kept += _size(text)
            unit.pieces.append(text.replace("\n", " "))

    def _field(self, element: ElementTree.Element) -> str:
        self.kept += sum(_size(text) for text in element.itertext())
        return _all(element)

    def _open(self, kind: str, inside: Unit) -> Unit:
        unit = Unit(kind, part=inside.part)
        self.units.append(unit)
        return unit

    def walk(self, element: ElementTree.Element, unit: Unit, *, top: bool = False) -> None:
        """Give the text of ``element`` to ``unit`` and open a new unit where one begins."""
        self._put(unit, element.text)
        for child in element:
            if not isinstance(child.tag, str):
                pass
            elif child.tag in LEFT_OUT:
                self.left_out[child.tag] += sum(_size(text) for text in child.itertext())
            elif child.tag in UNITS:
                self.walk(child, self._open(UNITS[child.tag], unit))
            elif child.tag in DOCUMENTS:
                self.loose = self._open("document", unit)
                self.walk(child, self.loose)
            else:
                self._child(child, self.loose if top else unit)
            self._put(self.loose if top else unit, child.tail)

    def _child(self, child: ElementTree.Element, unit: Unit) -> None:
        tag = child.tag
        if tag == "SECTNO" and unit.kind == "section" and unit.number is None:
            unit.number = clean_number(self._field(child)) or None
            unit.part = unit.part or part_of(unit.number)  # Title 43 prints parts such as 3800 whose sections are numbered 3809.1
        elif tag in ("SUBJECT", "RESERVED", "HD") and unit.kind not in ("other", "document") and not unit.heading and not any(piece.strip() for piece in unit.pieces) and _all(child):
            unit.heading = self._field(child)
            unit.reserved = tag == "RESERVED" or "[reserved]" in unit.heading.lower()
            if unit.kind == "part" and (match := _PART_HEADING.match(unit.heading)):
                unit.part = unit.number = match[1].replace("–", "-")
            elif unit.kind == "section" and unit.number is None and (match := _NUMBER_IN_HEADING.match(unit.heading)) and unit.part in (None, part_of(match[1])):
                unit.number, unit.heading = match[1], unit.heading[match.end():]
                unit.part = unit.part or part_of(unit.number)
        elif tag == "RESERVED":
            unit.reserved = True
            unit.pieces.append("\n")
            self.walk(child, unit)
        elif tag == "AUTH" and not unit.authority:
            unit.authority = self._field(child)
        elif tag in ("SOURCE", "CITA") and not unit.source_note:
            unit.source_note = self._field(child)
        elif tag == "GID":
            unit.pieces.append(" [image ")
            self.walk(child, unit)
            unit.pieces.append("] ")
        elif tag in ("ENT", "CHED"):
            self.walk(child, unit)
            unit.pieces.append(" | ")
        else:
            if tag in BLOCKS:
                unit.pieces.append("\n")
            self.walk(child, unit)
            if tag in BLOCKS:
                unit.pieces.append("\n")


def read_volume(content: bytes) -> Volume:
    """Every unit of one volume, in reading order, with an account of its characters."""
    root = ElementTree.fromstring(content)
    reader = _Reader()
    reader.walk(root, reader.units[0], top=True)
    units = [unit for unit in reader.units if unit.body or unit.heading or unit.number or unit.authority or unit.source_note]
    amended, revised = root.find(".//AMDDATE"), root.find(".//REVISED")
    return Volume(None if amended is None else _all(amended) or None, None if revised is None else _all(revised) or None, units, sum(_size(text) for text in root.itertext()), reader.kept, reader.left_out)
