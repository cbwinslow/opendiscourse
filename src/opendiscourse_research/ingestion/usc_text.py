"""Read the U.S. Code into units, notes and references, losing nothing silently. Two formats:

* a release of the Law Revision Counsel, one XML file a title (USLM), with the address of every reference;
* a yearly edition on GovInfo, one HTML file a title, whose comments name the place and the role of every piece. It marks no addresses.

A unit is a section, or a chapter, part or the like that holds sections. Its notes (amendments, effective dates, executive orders) are kept apart from its text.
"""

from __future__ import annotations

import hashlib
import html
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from xml.etree import ElementTree

UNITS = frozenset({"title", "subtitle", "chapter", "subchapter", "part", "subpart", "division", "subdivision", "article", "level", "section", "courtRule", "courtRules", "appendix",
                   "reorganizationPlan", "reorganizationPlans", "compiledAct"})
LEAVES = frozenset({"section", "courtRule"})
INLINE = frozenset({"ref", "date", "b", "i", "inline", "span", "sup", "sub", "a", "em", "strong", "small", "cap-smallcap", "num", "br", "img", "name", "role", "font", "u", "s"})
_AFTER_NUMBER = frozenset({"heading", "content", "chapeau"})
_SPACE = re.compile(r"[^\S\n]+")
#: Tags, for a count that does not depend on the reader. A bare "<" as in "<500" is text, and an address in quotes can hold a "<sup>".
_OPENING = re.compile(r"<title>U\.S\.C\. Title (\w+) - ([^<]*)</title>.*?>(?:Front Matter|Table Of Contents)<", re.DOTALL)
_MARKUP = re.compile(r"""<!--.*?-->|<!DOCTYPE[^>]*>|</?[A-Za-z](?:"[^"]*"|[^">])*>""", re.DOTALL)
_COMMENT = re.compile(r"\s*(documentid|field-start|field-end|itempath|expcite)\s*:?\s*(.*?)\s*$", re.DOTALL)
_ONE_SECTION = re.compile(r"^\d+[A-Za-z]*(-\d+[A-Za-z]*)*$")
_KINDS = {"sec.": "section", "secs.": "section", "rule": "courtRule", "rules": "courtRule", "form": "courtRule", "forms": "courtRule"}


@dataclass
class Text:
    """Words and the addresses they point to. Equal words with equal addresses are stored once."""

    parts: list[str] = field(default_factory=list)
    references: list[tuple[str, str]] = field(default_factory=list)
    _body: str | None = None

    @property
    def body(self) -> str:
        if self._body is None:
            lines = (_SPACE.sub(" ", line).strip(" |") for line in "".join(self.parts).replace("\u00ad", "").split("\n"))
            self._body = "\n".join(line for line in lines if line)
        return self._body

    @property
    def sha256(self) -> bytes:
        return hashlib.sha256("\0".join([self.body, *(f"{target}\1{printed}" for target, printed in self.references)]).encode()).digest()


@dataclass
class Note:
    topic: str | None
    heading: str = ""
    text: Text = field(default_factory=Text)


@dataclass
class Unit:
    """``parent`` is the place of the unit around it in ``Title.units``, from 1. ``status`` is empty for a unit in force."""

    kind: str
    title: str
    number: str | None = None
    identifier: str | None = None
    heading: str = ""
    parent: int | None = None
    status: str | None = None
    text: Text = field(default_factory=Text)
    credit: Text = field(default_factory=Text)
    notes: list[Note] = field(default_factory=list)


@dataclass
class Title:
    """One file. ``characters`` counts all its text without blanks, ``left_out`` what is in no unit."""

    units: list[Unit]
    characters: int
    kept: int
    left_out: Counter[str]
    current_through: date | None = None
    meta: dict[str, str] = field(default_factory=dict)


def _size(text: str | None) -> int:
    return len("".join((text or "").split()))


def _words(text: str) -> str:
    return " ".join(text.replace("\u00ad", "").split())


def _name(element: ElementTree.Element) -> str:
    return element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""


class _Release:
    def __init__(self, title: str) -> None:
        self.title, self.kept = title, 0
        self.units: list[Unit] = []
        self.left_out: Counter[str] = Counter()

    def _put(self, into: Text, text: str | None) -> None:
        if text:
            self.kept += _size(text)
            into.parts.append(text.replace("\n", " "))

    def _heading(self, child: ElementTree.Element, into: Text) -> str:
        words = "".join(child.itertext())
        self.kept += _size(words)
        into.references += [(one.get("href") or "", _words("".join(one.itertext()))) for one in child.iterfind(".//{*}ref") if one.get("href")]
        return _words(words)

    def unit(self, element: ElementTree.Element, parent: int | None) -> None:
        kind = _name(element)
        one = Unit(kind, self.title, identifier=element.get("identifier"), parent=parent, status=element.get("status"))
        self.units.append(one)
        place = len(self.units)
        self._put(one.text, element.text)
        for child in element:
            tag = _name(child)
            if tag == "num" and one.number is None:
                one.number = (child.get("value") or _words("".join(child.itertext()))) or None
                self.kept += _size("".join(child.itertext()))
            elif tag == "heading" and not one.heading and next(child.iterfind(".//{*}note"), None) is None:
                one.heading = self._heading(child, one.text)
            elif tag == "sourceCredit":
                self.content(child, one.credit)
                one.credit.parts.append("\n")
            elif tag == "notes":
                self.notes(child, one)
            elif tag in UNITS and (kind not in LEAVES or tag == "section"):
                self.unit(child, place)
            else:
                one.text.parts.append("\n")
                self.content(child, one.text)
                one.text.parts.append("\n")
            self._put(one.text, child.tail)

    def notes(self, element: ElementTree.Element, one: Unit) -> None:
        loose = Note(None)
        self._put(loose.text, element.text)
        for child in element:
            if _name(child) == "note":
                note = Note(child.get("topic"))
                one.notes.append(note)
                self._put(note.text, child.text)
                for part in child:
                    if _name(part) == "heading" and not note.heading and next(part.iterfind(".//{*}note"), None) is None:
                        note.heading = self._heading(part, note.text)
                    else:
                        note.text.parts.append("\n")
                        self.content(part, note.text)
                        note.text.parts.append("\n")
                    self._put(note.text, part.tail)
            else:
                loose.text.parts.append("\n")
                self.content(child, loose.text)
            self._put(loose.text, child.tail)
        if loose.text.body:
            one.notes.append(loose)

    def content(self, element: ElementTree.Element, into: Text) -> None:
        """All words below ``element``, a line for each block and `` | `` between the cells of a table."""
        self._put(into, element.text)
        previous = ""
        for child in element:
            tag = _name(child)
            block = tag not in INLINE and tag not in ("td", "th") and not (previous == "num" and tag in _AFTER_NUMBER)
            if block or tag == "br":
                into.parts.append("\n")
            self.content(child, into)
            if tag == "ref" and child.get("href"):
                into.references.append((child.get("href") or "", _words("".join(child.itertext()))))
            if tag in ("td", "th", "column"):
                into.parts.append(" | ")
            elif tag == "num":
                into.parts.append(" ")
            elif block:
                into.parts.append("\n")
            self._put(into, child.tail)
            previous = tag


def read_release(content: bytes) -> Title:
    """One title of a release, from its XML."""
    root = ElementTree.fromstring(content)
    title = _words("".join(next(root.iterfind(".//{*}docNumber"), root).itertext())).upper()
    if not re.fullmatch(r"\d+[A-Z]?", title):
        raise ValueError("the file does not say which title it holds")
    reader, meta = _Release(title), {}
    outside = Text()
    for child in root:
        tag = _name(child)
        if tag == "meta":
            reader.left_out["meta"] += _size("".join(child.itertext()))
            meta = {_name(one) + (f":{one.get('role')}" if one.get("role") else ""): _words("".join(one.itertext())) for one in child}
        elif tag in UNITS:
            reader.unit(child, None)
        elif tag == "main":
            reader._put(outside, child.text)
            for one in child:
                if _name(one) in UNITS:
                    reader.unit(one, None)
                else:
                    reader.content(one, outside)
                reader._put(outside, one.tail)
        else:
            reader.content(child, outside)
        reader._put(outside, child.tail)
    if outside.body:
        reader.units.append(Unit("other", title, text=outside))
    return Title(reader.units, sum(_size(text) for text in root.itertext()), reader.kept, +reader.left_out, None, meta)


class _Edition(HTMLParser):
    """The comments open a unit (``documentid``, ``itempath``) and say what each piece is (``field-start``)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.units: list[Unit] = []
        self.kept, self.left_out = 0, Counter[str]()
        self.fields: list[str] = []
        self.note: Note | None = None
        self.places: dict[tuple[str, str], int] = {}
        self.through: date | None = None
        self.in_note_heading = False
        self.heading: list[str] = []

    @property
    def into(self) -> Text | None:
        if not self.units:
            return None
        if self.note is not None:
            return self.note.text
        return self.units[-1].credit if self.fields and self.fields[-1] == "sourcecredit" else self.units[-1].text

    def handle_comment(self, data: str) -> None:
        found = _COMMENT.match(data)
        if not found:
            return
        what, value = found[1], found[2]
        if what == "documentid":
            self._open(value)
        elif what == "itempath":
            self._place(value)
        elif what == "field-start":
            self.fields.append(value)
            if value.endswith("-note") or value == "notes":
                self.note = Note(value.removesuffix("-note") if value != "notes" else None)
                self.units[-1].notes.append(self.note)
            elif value.endswith("head"):
                self.heading = []
                if (status := value.removesuffix("head")) not in ("", "title", "structural"):
                    self.units[-1].status = status
        elif what == "field-end":
            if not self.fields or self.fields.pop() != value:
                raise ValueError(f"the piece {value!r} ends where another one is open")
            if value.endswith("head") and not value.endswith("-note"):
                self.units[-1].heading = _words("".join(self.heading))
            elif value.endswith("-note"):
                self.note = next((one for one in self.units[-1].notes if one.topic is None), None) if "notes" in self.fields else None
            elif value == "notes":
                self.note = None

    def _open(self, value: str) -> None:
        if self.fields:
            raise ValueError(f"the unit {value.split()[0]} starts inside {self.fields[-1]!r}")
        title, _, number = value.split()[0].partition("_")
        day = re.search(r"currentthrough:(\d{4})(\d\d)(\d\d)", value)
        if day:
            self.through = date(int(day[1]), int(day[2]), int(day[3]))
        number = number.strip("_[]").replace("_", " ")
        self.units.append(Unit("other", title.upper(), number=number or None))

    def _place(self, value: str) -> None:
        one, path = self.units[-1], value.strip("/").split("/")
        last = path[-1].strip("[]").split(" ", 1)
        if len(path) == 1 and not one.number:  # some appendices leave the title out of every path
            one.kind, one.number, one.identifier = "title", one.title, f"/us/usc/t{one.title.lower()}"
        else:
            word = last[0].casefold()
            one.kind = _KINDS.get(word, word if word in UNITS else "other")
            if one.kind == "section":
                if one.number and _ONE_SECTION.match(one.number):
                    one.identifier = f"/us/usc/t{one.title.lower()}/s{one.number}"
            elif one.kind == "other":  # a heading without a level, such as "Organization of Federal Land Banks"
                one.number = None
            else:
                one.number = last[1].split(". ")[0] if len(last) > 1 else one.number  # "TITLE I. APPLICABILITY OF RULES"
        for depth in range(len(path) - 1, 0, -1):
            if (found := self.places.get((one.title, "/".join(path[:depth])))) is not None:
                one.parent = found
                break
        self.places.setdefault((one.title, "/".join(path)), len(self.units))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "h4" and self.note is not None and self.note.topic is not None and not self.note.heading and not self.note.text.body:
            self.in_note_heading = True
        elif (into := self.into) is not None and tag not in INLINE - {"br"} and tag not in ("td", "th"):
            into.parts.append("\n")
            into._body = None

    def handle_endtag(self, tag: str) -> None:
        if tag == "h4" and self.in_note_heading and self.note is not None:
            self.in_note_heading, self.note.heading = False, _words(self.note.heading)
        elif (into := self.into) is not None and tag not in INLINE:
            into.parts.append(" | " if tag in ("td", "th") else "\n")
            into._body = None

    def handle_data(self, data: str) -> None:
        size = _size(data)
        if not self.units:
            self.left_out["front lines"] += size
            return
        self.kept += size
        if self.in_note_heading and self.note is not None:
            self.note.heading += data
        elif self.fields and self.fields[-1].endswith("head"):
            self.heading.append(data)
        elif (into := self.into) is not None:
            into.parts.append(data.replace("\n", " "))
            into._body = None


def read_edition(content: bytes) -> Title:
    """One title of a yearly edition, or its appendix, from its HTML."""
    page = content.decode("utf-8").replace("\x00", "")  # the files of 1995 and 1996 end lines with it; PostgreSQL holds none
    if "<!-- documentid:" not in page and (opening := _OPENING.search(page[:3000])):  # the notes and table of a title that has no page of its own
        page = page.replace("<!-- field-start:", f"<!-- documentid:{opening[1]}_ --><!-- itempath:/{opening[1]} --><!-- field-start:", 1)
    reader = _Edition()
    # Python reads comments inside <title> as text; those of the early editions hold the publisher's own notes on the file.
    reader.feed(re.sub(r"<title>.*?</title>", lambda found: re.sub(r"<!--.*?-->", "", found[0], flags=re.DOTALL), page, count=1, flags=re.DOTALL))
    reader.close()
    if not reader.units:
        raise ValueError("the file holds no part of the Code")
    if opening := _OPENING.search(page[:3000]):
        reader.units[0].heading = reader.units[0].heading or _words(html.unescape(f"TITLE {opening[1]}—{opening[2]}"))
    if reader.fields:
        raise ValueError(f"the file ends inside {reader.fields[-1]!r}")
    repeated = Counter(unit.identifier for unit in reader.units if unit.kind == "section" and unit.title[-1:].isalpha())
    for unit in reader.units:
        unit.notes = [note for note in unit.notes if note.heading or note.text.body]
        if repeated[unit.identifier] > 1:  # an appendix holds several acts, each with its own section 1
            unit.identifier = None
    return Title(reader.units, _size(html.unescape(_MARKUP.sub("", page))), reader.kept, +reader.left_out, reader.through)
