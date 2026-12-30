"""The words of each Senate amendment, cut out of the Congressional Record pages where they are printed.

Congress.gov says on which page an amendment is printed (``core.amendment_text``); the page is in the retained issue
(``govinfo.congressional_record``). Since about 2003 most amendments have a page of their own. Before that one page holds up to
245 of them, and the printed number is what separates them. The Senate prints it in four layouts:

``SA``       ``SA 396. Mr. REED submitted an amendment ...`` (since 2001)
``heading``  ``LEVIN (AND McCONNELL) AMENDMENT NO. 170`` (before 2001)
``floor``    ``Amendment No. 2373`` above the words, inside a debate
``read``     ``... proposes an amendment numbered 1165. The amendment is as follows:``, read only where the page has none of the others

Nothing is matched by name, and nothing is guessed: an amendment printed in two versions keeps both, a text printed once for a
group says so (``shared_with``), an amendment whose page is not in the issue is looked up by its number in the issues of that day (``on_linked_page`` is false), a text that may run on into the next one is marked ``doubtful``, and an amendment whose words are not found keeps a row without words. House amendments are left out,
because the Record prints another number for them than the official one.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..db import connect
from ..files import Member, members
from ..models.executive_business import WORDS_FROM
from .connector import BaseConnector, ConnectorContext
from .govinfo_record import html_to_text

_NUMBERS = r"(?P<numbers>\d[\d,]*(?:(?:\s*,\s*|\s*,?\s+and\s+|\s*-\s*|\s+through\s+|\s+to\s+)\d+)*)"
#: The Record misprints the word: AMEMDMENT, AMENDMDNT, AMENDEMENT, anendment.
_WORD = r"(?i:a[mn][a-z]{2,4}d[a-z]{2,6})\.?"
#: Not in a note on a correction, which quotes the heading and ends it with ". . .".
_SA = re.compile(r"^ {0,8}S[Aa][.,]? (?P<numbers>\d+)[.,]?[ ]+(?=[MS(])(?![^\n]*\. \. \.)", re.MULTILINE)
_HEADING = re.compile(
    r"^ {3,}[A-Z(][^\n_]*?(?:\n {3,}[^\n_]*?)?(?:(?:[ ]+|[ ]*\n {3,})A[MN][A-Z]{2,4}D[A-Z]{2,6}\.?|\(AND [A-Z][^\n)]*\))\s+N[Oo][Ss]?\.?\s+(?i:" + _NUMBERS + r")[^\n]*$", re.MULTILINE)
_FLOOR = re.compile(
    r"^ {8,}(?:\[\[Page [^\]]*\]\] ?)?" + _WORD + r"\s+(?:(?i:nos?)\.?\s+" + _NUMBERS + r"[^\n]*|(?P<alone>\d+)[ ]*)$", re.MULTILINE)
_READ = re.compile(
    r"\b(?:amendment\s+numbered|propos\w+\s+an\s+amendment\s+No\.)\s+(?P<numbers>\d+)(?!\d)(?:(?!amendments?\s+numbered|\bpropos)[^\0]){0,1700}?(?<!\bread)\s+as\s+follows:[ ]*\n"
    r"(?!\s*\[Roll)", re.IGNORECASE)
_PAGE = re.compile(r"\[\[Page [^\]]*\]\]")
#: Where the debate goes on after the words of an amendment.
_SPEECH = re.compile(
    r"^ {2}(?:(?:Mr|Mrs|Ms|Miss)\. [A-Z][A-Za-z'\- ]+(?: of [A-Z][a-z A-Z]+)?\.|The (?:PRESIDING OFFICER|ACTING PRESIDENT|PRESIDENT|VICE PRESIDENT)"
    r"|The (?:legislative|bill|assistant|senior|journal)[a-z ]* clerk)", re.MULTILINE)
#: After the words of an amendment that was read out, a paragraph of the debate or the next heading.
_NEXT = re.compile(r"^(?: {2}[A-Z]| {8,}(?i:amendments? no))", re.MULTILINE)
_PURPOSE = re.compile(r"^\s*\(Purpose:.*?\)\s*$", re.DOTALL | re.MULTILINE)
#: A heading above something else than the amendment's words.
_OTHER = re.compile(r"\s*(?:At the request of|\(?The text of the amendment)")
_RULE = re.compile(r"\n {10,}_{3,}[ ]*(?=\n|$)")
#: The heading of an amendment, wherever it stands; used only to notice that one was missed.
_ANY_HEADING = re.compile(r"^(?:[ ]{0,8}S\.?[ ]?A[.,]? ?(\d+)[.,]? +[MS(]|[ ]{10,}[^\n]{0,60}?" + _WORD + r"\s+(?i:n[o0]s?|numbered)?\.?\s*(\d+)[^\n]{0,40}$)", re.MULTILINE)
_SENATE_PAGE = re.compile(r"-PgS\d[^/]*\.html?$")
_ORDER = {"SA": 0, "heading": 1, "floor": 2, "read": 3}


@dataclass(frozen=True)
class Piece:
    """The words printed for one amendment number, or for a group of them."""

    number: str
    layout: str
    shared_with: int
    words: str

    @property
    def doubtful(self) -> bool:
        """Whether it may run on into the next amendment: another number's heading stands in it, or a rule that is not just the end of a printed page."""
        first = 0 if self.layout == "read" else self.words.find("\n") + 1
        if not self.shared_with and any((found[1] or found[2]) != self.number for found in _ANY_HEADING.finditer(self.words, first)):
            return True
        return any(not self.words[rule.end():].lstrip().startswith("[[Page") for rule in _RULE.finditer(self.words))


def _numbers(printed: str) -> list[str]:
    ranges = re.sub(r"\s+(?:through|to)\s+|\s*-\s*", "-", printed, flags=re.IGNORECASE)
    found: list[int] = []
    for first, last in re.findall(r"(\d+)(?:-(\d+))?", ranges):
        found += range(int(first), int(last) + 1) if last and 0 < int(last) - int(first) < 300 else [int(first)]
    return [str(number) for number in dict.fromkeys(found)]


def _trimmed(words: str) -> str:
    """Without the rule that separates it from the next amendment, and the title of the next bill below that rule."""
    while rule := next(reversed(list(_RULE.finditer(words))), None):
        below = words[rule.end():].strip()
        if below and (len(below) > 200 or below != below.upper()):
            break
        words = words[:rule.start()]
    return words.rstrip()


def _has_words(piece: str, layout: str) -> bool:
    body = piece.partition("\n")[2]
    if layout == "floor":
        body = _PURPOSE.sub("", body)
        return len(re.sub(r"[\s_]+", "", body)) >= 8 and not _OTHER.match(body)
    introduced = re.search(r"\bas\s+follows:", piece)
    if introduced:
        return len(re.sub(r"[\s_]+", "", piece[introduced.end():])) >= 8
    # Without "as follows" it can be a line of the day's list: "SA 68. Mr. KOHL submitted an amendment ...; which was ordered to lie on the table."
    # The mark of a new printed page inside that line is no paragraph.
    return "\n\n" in re.sub(r"\s*\[\[Page [^\]]*\]\]\s*", "\n", _trimmed(piece)).strip() and len(re.sub(r"[\s_]+", "", body)) >= 60


def cut(page: str) -> list[Piece]:
    """Every amendment printed on a page. A heading without any words below it is left out."""
    marks = [(m.start(), "SA", _numbers(m["numbers"])) for m in _SA.finditer(page)]
    marks += [(m.start(), "heading", _numbers(m["numbers"])) for m in _HEADING.finditer(page)]
    taken = {start for start, _, _ in marks}
    marks = sorted(marks + [(m.start(), "floor", _numbers(m["numbers"] or m["alone"])) for m in _FLOOR.finditer(page) if m.start() not in taken])
    # "LEAHY AMENDMENT NO. 3803 / Mr. LEAHY proposed ... as follows: / Amendment No. 3803" is one amendment under two headings.
    marks = [mark for before, mark in zip([None, *marks], marks, strict=False)
             if not (before and before[1] != "floor" and mark[1] == "floor" and mark[2] == before[2])]
    pieces = []
    for at, (start, layout, numbers) in enumerate(marks):
        end = marks[at + 1][0] if at + 1 < len(marks) else len(page)
        if layout != "SA" and (speech := _SPEECH.search(page, start + (5 if layout == "floor" else 400), end)):
            end = speech.start()
        words = page[start:end]
        if _has_words(words, layout):
            pieces += [Piece(number, layout, len(numbers) - 1, _trimmed(words)) for number in numbers]
    printed = {piece.number for piece in pieces}
    for found in _READ.finditer(page):
        end = _NEXT.search(page, found.end())
        words = page[found.end():end.start() if end else len(page)]
        if found["numbers"] not in printed and len(re.sub(r"\s+", "", words)) >= 8:
            pieces.append(Piece(found["numbers"], "read", 0, _trimmed(words).lstrip("\n")))
    return pieces


def _bare(words: str) -> str:
    return re.sub(r"\W", "", _PAGE.sub("", words))


def _best(found: Iterable[tuple[str, Piece]]) -> list[tuple[str, Piece]]:
    """The texts of one amendment with their pages: those of a group only where it has none of its own, and none that another one contains."""
    found = list(found)
    own = [item for item in found if not item[1].shared_with] or found
    kept: list[tuple[str, Piece]] = []
    for page, piece in sorted(own, key=lambda item: _ORDER[item[1].layout]):
        body = _bare(_PURPOSE.sub("", piece.words if piece.layout == "read" else piece.words.partition("\n")[2]))
        if not any(body in _bare(other.words) for _, other in kept):
            kept.append((page, piece))
    return kept


class _Issue:
    """The Senate pages of one retained issue; each is read and cut at most once."""

    def __init__(self, path: Path) -> None:
        self._members: dict[str, Member] = {member.name.rsplit("/", 1)[-1].rsplit(".", 1)[0]: member for member in members(path, lambda name: bool(_SENATE_PAGE.search(name)))}
        self._cut: dict[str, dict[str, list[Piece]]] = {}

    def page(self, key: str) -> dict[str, list[Piece]]:
        if key not in self._cut:
            by_number: dict[str, list[Piece]] = defaultdict(list)
            if member := self._members.get(key):
                with member.open() as file:
                    for piece in cut(html_to_text(file.read())):
                        by_number[piece.number].append(piece)
            self._cut[key] = by_number
        return self._cut[key]

    def anywhere(self, number: str) -> list[tuple[str, Piece]]:
        """The amendment on any page of the issue, from its best layout only."""
        found = _best((key, piece) for key in self._members for piece in self.page(key).get(number, []))
        best = min((_ORDER[piece.layout] for _, piece in found), default=0)
        return [(key, piece) for key, piece in found if _ORDER[piece.layout] == best]


class AmendmentWordsConnector(BaseConnector):
    """Cut the Senate amendments of one Congress out of the retained Record. Reads no network; a rerun replaces the Congress."""

    source_id = "govinfo.congressional_record"

    def __init__(self, congress: int, *, report: Callable[[str], None] | None = None) -> None:
        super().__init__()
        if congress < WORDS_FROM:
            raise ValueError(f"Congress.gov gives the page of an amendment from the {WORDS_FROM}th Congress on, not for the {congress}th")
        self.congress, self.report = congress, report or (lambda _text: None)
        self.links: dict[str, set[str]] = defaultdict(set)
        self.held: dict[str, tuple[str, Path]] = {}
        self.of_day: dict[str, list[tuple[str, Path]]] = defaultdict(list)

    def run_parameters(self) -> dict[str, Any]:
        return {"congress": self.congress, "part": "amendment words"}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        """The page or pages of every amendment, and the retained issue of each page.

        Congress.gov calls the pages of 2021-02-04 part 2 where GovInfo calls them part 1; such a page is looked up under both names.
        """
        with connect() as conn:
            for row in conn.execute(
                "SELECT DISTINCT amendment_number AS number, substring(url FROM '/(CREC-[^/]+)[.](?:pdf|htm|html|txt)$') AS page FROM core.amendment_text "
                "WHERE amendment_congress = %s AND amendment_type = 'SAMDT' AND url IS NOT NULL", (self.congress,)):
                if row["page"]:
                    self.links[row["number"]].add(row["page"])
            pages = sorted(set().union(*self.links.values())) if self.links else []
            wanted = sorted({*pages, *(page.replace("-pt2-", "-pt1-") for page in pages)})
            for at in range(0, len(wanted), 1000):
                for row in conn.execute(
                    "SELECT d.source_key, a.artifact_id, a.local_path FROM core.document d JOIN ingest.artifact a USING (artifact_id) "
                    "WHERE d.document_type = 'govinfo_crec_granule' AND d.source_key = ANY(%s)", (wanted[at:at + 1000],)):
                    self.held[row["source_key"]] = (str(row["artifact_id"]), Path(row["local_path"]))
            for row in conn.execute(
                "SELECT substring(artifact_key FROM '^govinfo-crec/(CREC-[0-9]{4}-[0-9]{2}-[0-9]{2})') AS day, artifact_id, local_path "
                "FROM ingest.current_artifact WHERE dataset_id = %s AND status = 'loaded'", (self.source_id,)):
                if row["day"]:
                    self.of_day[row["day"]].append((str(row["artifact_id"]), Path(row["local_path"])))
        return ctx

    def _held_name(self, page: str) -> str | None:
        return next((name for name in (page, page.replace("-pt2-", "-pt1-")) if name in self.held), None)

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        """Replace the Congress in one transaction, an issue at a time."""
        run = self.start_run()
        issues: dict[tuple[str, Path], dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
        for number, pages in self.links.items():
            for page in pages:
                if name := self._held_name(page):
                    issues[self.held[name]][number].add(name)
            if not any(map(self._held_name, pages)):  # Congress.gov names a page that the issue does not have
                for issue_of_day in {found for page in pages for found in self.of_day.get(page[:15], [])}:
                    issues[issue_of_day].setdefault(number, set())
        with connect() as conn:
            conn.execute(
                "CREATE TEMP TABLE found (number text, on_linked_page boolean, place int, page_key text, layout text, shared_with int, doubtful boolean, words text, digest text, artifact uuid) ON COMMIT DROP")
            for done, ((artifact, path), wanted) in enumerate(sorted(issues.items(), key=lambda item: str(item[0][1])), start=1):
                issue, rows = _Issue(path), []
                for number, pages in wanted.items():
                    pieces = _best((page, piece) for page in sorted(pages) for piece in issue.page(page).get(number, []))
                    linked = bool(pieces)
                    rows += [(number, linked, _ORDER[piece.layout], page, piece.layout, piece.shared_with, piece.doubtful, piece.words, _bare(piece.words), artifact)
                             for page, piece in (pieces or issue.anywhere(number))]
                with conn.cursor() as cur:
                    cur.executemany("INSERT INTO found VALUES (%s, %s, %s, %s, %s, %s, %s, %s, md5(%s), %s)", rows)
                if done % 20 == 0:
                    self.report(f"{self.congress}: {done:,} of {len(issues):,} issues of the Record")
            conn.execute("DELETE FROM core.amendment_words WHERE amendment_congress = %s", (self.congress,))
            # A text on a linked page stands before one found elsewhere that day, and one of its own before one shared with a group.
            conn.execute(
                "WITH usable AS (SELECT *, rank() OVER (PARTITION BY number ORDER BY on_linked_page DESC, shared_with > 0) AS standing FROM found), "
                "once AS (SELECT DISTINCT ON (number, digest) * FROM usable WHERE standing = 1 ORDER BY number, digest, place, page_key) "
                "INSERT INTO core.amendment_words (amendment_congress, amendment_type, amendment_number, entry, page_key, on_linked_page, layout, shared_with, doubtful, words, source_artifact_id) "
                "SELECT %s::int, 'SAMDT', number, row_number() OVER (PARTITION BY number ORDER BY place, page_key, digest), page_key, on_linked_page, layout, shared_with, doubtful, words, artifact FROM once",
                (self.congress,))
            stored = {row["amendment_number"] for row in conn.execute("SELECT DISTINCT amendment_number FROM core.amendment_words WHERE amendment_congress = %s", (self.congress,))}
            without = sorted(set(self.links) - stored, key=int)
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO core.amendment_words (amendment_congress, amendment_type, amendment_number, entry, page_key, on_linked_page) VALUES (%s, 'SAMDT', %s, 1, %s, true)",
                    [(self.congress, number, min(self.links[number])) for number in without])
            conn.commit()
        not_held = sorted({page for pages in self.links.values() for page in pages if not self._held_name(page)})
        run.record_count = len(stored)
        run.record_target("core.amendment_words", f"congress={self.congress}", inserted=len(self.links), parsed=len(self.links), rejected=0)
        self.result = {"congress": self.congress, "amendments": len(self.links), "with_words": len(stored), "not_found": without, "pages_not_held": not_held}
        return ctx
