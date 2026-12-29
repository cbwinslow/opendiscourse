"""Read laws in the USLM format (Statutes at Large volumes and single public laws) into documents and their pieces, losing nothing silently.

A document is a law, resolution, proclamation, treaty or the like. Its pieces are the sections (articles in treaties) and the text around them, in reading order.
Notes in the margin are kept apart, because they would stand in the middle of a sentence. What belongs to no document (prefaces, indexes) becomes
a document of its own kind.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from xml.etree import ElementTree

DOCUMENTS = {"pLaw": "law", "resolution": "resolution", "presidentialDoc": "presidential"}
PIECES = frozenset({"section", "article"})
#: Page numbers and running heads stand between the lines; the metadata goes to columns.
LEFT_OUT = frozenset({"page", "centerRunningHead", "meta"})
MARGIN = frozenset({"sidenote"})
QUOTED = frozenset({"quotedContent", "quotedText"})
BLOCKS = frozenset({"p", "section", "article", "subsection", "paragraph", "subparagraph", "clause", "subclause", "item", "subitem", "level", "title", "subtitle", "part", "subpart", "chapter", "subchapter", "division",
                    "heading", "content", "chapeau", "continuation", "proviso", "tr", "listItem", "referenceItem", "note", "footnote", "longTitle", "enactingFormula", "action", "signature", "appropriations", "quotedContent", "recital", "block", "table"})
_INLINE_AFTER_NUMBER = frozenset({"heading", "content", "chapeau"})
_DROPPED_META = frozenset({"rights", "publisher", "format", "language"})
_LAW = re.compile(r"^(public|private) law$", re.IGNORECASE)
_SPACE = re.compile(r"[^\S\n]+")


@dataclass
class Piece:
    """``kind`` is text, section, article or history (how Congress passed it)."""

    kind: str
    number: str | None = None
    heading: str = ""
    page: str | None = None
    parts: list[str] = field(default_factory=list)
    margin: list[str] = field(default_factory=list)
    references: list[tuple[str | None, str, bool]] = field(default_factory=list)

    @property
    def body(self) -> str:
        return _lines(self.parts)

    @property
    def margin_notes(self) -> str:
        return _lines(self.margin)


@dataclass
class Document:
    kind: str
    meta: dict[str, list[str]] = field(default_factory=dict)
    pieces: list[Piece] = field(default_factory=list)
    page: str | None = None
    #: The true number where the publisher's is wrong (``inventory/law_numbers.yaml``).
    corrected_number: str | None = None

    def first(self, name: str) -> str | None:
        return next(iter(self.meta.get(name, ())), None)

    @property
    def law_number(self) -> str | None:
        """``98-186`` for a public or private law since 1957, the form ``core.bill_law`` uses."""
        if self.corrected_number:
            return self.corrected_number
        number, congress = self.first("docNumber"), self.first("congress")
        return f"{congress}-{number}" if number and congress and _LAW.match(self.first("type") or "") else None

    @property
    def citation(self) -> str | None:
        """``97 Stat. 1315``."""
        return next((one for one in self.meta.get("citableAs", ()) if " Stat. " in one), None)


@dataclass
class LawFile:
    """``characters`` counts all text without blanks, ``left_out`` what is in no piece, by element."""

    documents: list[Document]
    characters: int
    kept: int
    left_out: Counter[str]


def _lines(parts: list[str]) -> str:
    lines = (_SPACE.sub(" ", line).strip(" |") for line in "".join(parts).replace("\u00ad", "").split("\n"))
    return "\n".join(line for line in lines if line)


def _size(text: str | None) -> int:
    return len("".join((text or "").split()))


def _all(element: ElementTree.Element) -> str:
    return " ".join("".join(element.itertext()).replace("\u00ad", "").split())


def _name(element: ElementTree.Element) -> str:
    return element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""


def read_date(printed: str | None) -> date | None:
    """``1983-11-30`` or ``February 8, 2019``; None for anything else."""
    for form in ("%Y-%m-%d", "%B %d, %Y", "%b. %d, %Y"):
        try:
            return datetime.strptime((printed or "").strip().replace("Sept.", "Sep."), form).date()  # noqa: DTZ007 - a printed day has no time zone
        except ValueError:
            continue
    return None


class _Reader:
    def __init__(self) -> None:
        self.documents: list[Document] = []
        self.left_out: Counter[str] = Counter()
        self.kept = 0
        self.page: str | None = None
        self.document: Document | None = None
        self.piece: Piece | None = None
        self.outside = "other"

    def _open(self, kind: str) -> Piece:
        if self.document is None:
            self.document = Document(self.outside, page=self.page)
            self.documents.append(self.document)
        self.piece = Piece(kind, page=self.page)
        self.document.pieces.append(self.piece)
        return self.piece

    def _put(self, text: str | None, margin: bool) -> None:
        if not text:
            return
        if self.piece is None:
            if not text.strip():
                return
            self._open("text")
        assert self.piece is not None
        self.kept += _size(text)
        (self.piece.margin if margin else self.piece.parts).append(text.replace("\n", " "))

    def _break(self, margin: bool, mark: str = "\n") -> None:
        if self.piece is not None:
            (self.piece.margin if margin else self.piece.parts).append(mark)

    def _leave(self, child: ElementTree.Element, tag: str) -> None:
        self.left_out[tag] += sum(_size(text) for text in child.itertext())
        if tag == "page":
            self.page = (child.get("identifier") or _all(child)).rsplit("/", 1)[-1] or self.page
            if self.document is not None and self.document.page is None:
                self.document.page = self.page
            if self.piece is not None and self.piece.page is None:
                self.piece.page = self.page
        elif tag == "meta" and self.document is not None:
            for one in child:
                if (value := _all(one)) and _name(one) not in _DROPPED_META:
                    self.document.meta.setdefault(_name(one), []).append(value)

    def walk(self, element: ElementTree.Element, *, margin: bool = False, quoted: bool = False) -> None:
        self._put(element.text, margin)
        previous = ""
        for child in element:
            tag = _name(child)
            if tag in LEFT_OUT:
                self._leave(child, tag)
            elif tag in DOCUMENTS and (self.document is None or self.document.kind not in DOCUMENTS.values()):
                self.document, self.piece = Document(DOCUMENTS[tag], page=self.page), None
                self.documents.append(self.document)
                self.walk(child)
                self.document = self.piece = None
            elif tag in ("preface", "backMatter") and (self.document is None or self.document.kind not in DOCUMENTS.values()):
                self.outside, self.document, self.piece = tag, None, None
                self.walk(child)
                self.outside, self.document, self.piece = "other", None, None
            elif tag in PIECES and not quoted and not margin:
                before = self.piece
                self._open(tag)
                self.walk(child)
                self.piece = before if before is not None and before.kind in PIECES else None
            elif tag == "legislativeHistory":
                self._open("history")
                self.walk(child)
                self.piece = None
            else:
                self._other(child, tag, previous, margin, quoted)
            self._put(child.tail, margin)
            previous = tag

    def _other(self, child: ElementTree.Element, tag: str, previous: str, margin: bool, quoted: bool) -> None:
        piece = self.piece
        if piece is not None and piece.kind in PIECES and not margin and not quoted and not any(part.strip() for part in piece.parts):
            if tag == "num" and piece.number is None:
                self.kept += sum(_size(text) for text in child.itertext())
                piece.number = (child.get("value") or _all(child)).strip() or None
                return
            if tag == "heading" and not piece.heading:  # read like any text, so that a margin note or page number in it goes where it belongs
                before, piece.parts = piece.parts, []
                self.walk(child)
                piece.heading, piece.parts = " ".join(_lines(piece.parts).split()), before
                return
        aside, block = margin or tag in MARGIN, tag in BLOCKS and not (previous == "num" and tag in _INLINE_AFTER_NUMBER)
        if block or (aside and not margin):
            self._break(aside)
        self.walk(child, margin=aside, quoted=quoted or tag in QUOTED)
        if tag == "ref" and self.piece is not None:
            self.piece.references.append((child.get("href") or None, _all(child), aside))
        if tag in ("td", "th"):
            self._break(aside, " | ")
        elif tag in ("num", "designator", "label"):
            self._break(aside, " ")
        elif block:
            self._break(aside)


def read_laws(content: bytes) -> LawFile:
    """Every document of one file, in reading order, with an account of its characters."""
    root = ElementTree.fromstring(content)
    top = ElementTree.Element("file")
    top.append(root)
    reader = _Reader()
    reader.walk(top)
    for document in reader.documents:
        document.pieces = [one for one in document.pieces if one.body or one.heading or one.number or one.margin_notes or one.references]
    documents = [one for one in reader.documents if one.pieces or one.kind in DOCUMENTS.values()]
    return LawFile(documents, sum(_size(text) for text in root.itertext()), reader.kept, reader.left_out)
