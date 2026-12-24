"""Reader for the FEC's official federal election results: one workbook per election year since 2002.

Every candidate line and every printed total is kept as a line, and each vote count on it as a row of its own, because the sheets have
between one and eleven rounds side by side. The workbooks differ in their column names, so each sheet is read by its own heading.
Summary sheets repeat the results and are not read. 2024 has votes for President only; for Congress it lists who was on the ballot.
"""

from __future__ import annotations

import datetime as dt
import io
import re
import warnings
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member
from .census_files import STATE_FIPS, IncompleteCoverageError

Row = tuple[str, tuple[Any, ...]]

FEC_ID = re.compile(r"\b[HSP]\d[A-Z0-9]{2}\d{5}\b")
_NUMBER = re.compile(r"-?\d+(\.\d+)?(E-?\d+)?", re.IGNORECASE)
_VOTES = re.compile(r"(\[)?(\d{1,3}(?:,\d{3})+|\d+)(\])?([*?]*)")
#: Columns past this one are formatting; no workbook has a heading there.
WIDTH = 40

#: Heading in capitals, without what is in brackets, and the column it fills.
_COLUMNS = {
    "FEC ID": "fec_id", "FEC ID#": "fec_id", "STATE ABBREVIATION": "state", "DISTRICT": "district", "D": "district", "(I)": "incumbent",
    "INCUMBENT INDICATOR": "incumbent", "FIRST NAME": "first_name", "LAST NAME": "last_name", "LAST NAME, FIRST": "name", "CANDIDATE NAME": "name",
    "CANDIDATE NAME (FIRST)": "first_name", "CANDIDATE NAME (LAST)": "last_name", "CANDIDATE NAME (LAST, FIRST)": "name",
    "TOTAL VOTES": "label", "PARTY": "party", "GENERAL ELECTION DATE": "date", "PRIMARY DATE": "date", "PE WINNER INDICATOR": "primary_winner",
    "SPECIAL PE/CONVENTION/RUNOFF WINNER INDICATOR": "primary_winner", "GE WINNER INDICATOR": "general_winner", "WINNER INDICATOR": "general_winner",
    "SPECIAL GE/RUNOFF WINNER INDICATOR": "general_winner", "ELECTORAL VOTES": "electoral_votes", "MEMBER WHOSE DEATH OR RESIGNATION CREATED THE VACANCY": "vacancy",
    "NOTES": "notes", "FOOTNOTES": "notes", "SPECIAL ELECTION DATES AND FOOTNOTES": "notes", "ADDITIONAL FOOTNOTES": "notes",
}
#: The same for the vote columns, whose heading ends in ``%`` when it is the share.
_STAGES = {
    "PRIMARY": "primary", "PRIMARY VOTES": "primary", "PRIMARY RESULTS": "primary", "RUNOFF": "runoff", "RUNOFF VOTES": "runoff", "RUNOFF RESULTS": "runoff",
    "GENERAL": "general", "GENERAL VOTES": "general", "GENERAL RESULTS": "general", "TOTAL VOTES #": "general",
    "GE RUNOFF": "general_runoff", "GENERAL RUNOFF": "general_runoff", "GENERAL RUNOFF RESULTS": "general_runoff", "GE RUNOFF ELECTION": "general_runoff",
    "GE RUNOFF ELECTION VOTES": "general_runoff", "COMBINED": "combined_parties", "COMBINED GE PARTY TOTALS": "combined_parties", "COMBINED GE PARTY": "combined_parties",
    "CONVENTION": "convention_1", "CONVENTION VOTES": "convention_1", "CONVENTION VOTES 1ST BALLOT": "convention_1", "CONVENTION FIRST BALLOT": "convention_1",
    "CONVENTION VOTES 2ND BALLOT": "convention_2", "CONVENTION 2ND BALLOT": "convention_2", "CONVENTION VOTES 3RD BALLOT": "convention_3", "CONVENTION 3RD BALLOT": "convention_3",
    "FIRST BALLOT": "convention_1", "SECOND BALLOT": "convention_2", "THIRD BALLOT": "convention_3", "FOURTH BALLOT": "convention_4", "FIFTH BALLOT": "convention_5",
}
_CONTESTS = (("CONVENTION", "convention"), ("SPECIAL ELECTION", "special"), ("NEW ELECTION", "special"), ("PRES GENERAL", "president_general"),
             ("PRES PRIMARY", "president_primary"), ("BALLOT", "ballot"), ("SPEC GEN BALLOT", "ballot"), ("HOUSE", "congress"), ("SENATE", "congress"))


def results_file(name: str) -> bool:
    return name.lower().endswith((".xls", ".xlsx"))


def _text(value: Any) -> str:
    return "" if value is None else re.sub(r"\s+", " ", str(value)).strip()


def _sheets(member: Member) -> Iterator[tuple[str, list[list[Any]]]]:
    """Every sheet with its cells, from the old or the new kind of workbook."""
    with member.archive.open("rb") as raw:
        content = raw.read()
    if content[:2] == b"PK":
        import openpyxl

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # odd page footers
            book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            for sheet in book.worksheets:
                yield sheet.title.strip(), [list(row) for row in sheet.iter_rows(max_col=WIDTH, values_only=True)]
            book.close()
    else:
        import xlrd

        for sheet in xlrd.open_workbook(file_contents=content).sheets():
            yield sheet.name.strip(), [sheet.row_values(number)[:WIDTH] for number in range(sheet.nrows)]


def _stage(heading: str) -> tuple[str, str] | None:
    """The round of a vote column and whether it holds votes or a share."""
    kind = "share" if "%" in heading else "votes"
    if found := re.search(r"(\d)(?:ST|ND|RD|TH) ROUND RCV|(?:RCV\) )?ROUND (\d)\b", heading):
        return f"round_{found[1] or found[2]}", kind
    plain = " ".join(re.sub(r"\([^)]*\)|%", " ", heading).split())
    return (_STAGES[plain], kind) if plain in _STAGES else None


def _headings(cells: list[Any], where: str) -> dict[int, str | tuple[str, str]]:
    """What each column holds. An unknown heading stops the load, so that no figure is lost or misread."""
    texts = [_text(cell).upper() for cell in cells]
    places: dict[int, str | tuple[str, str]] = {}
    for column, text in enumerate(texts):
        plain = " ".join(re.sub(r"\((?!I\)|FIRST\)|LAST\)|LAST, FIRST\))[^)]*\)", " ", text).split())
        if text == "STATE":
            places[column] = "state_name" if "STATE ABBREVIATION" in texts else "state"
        elif plain in _COLUMNS or plain.replace("(I)", "").strip() in _COLUMNS:
            places[column] = _COLUMNS.get(plain) or _COLUMNS[plain.replace("(I)", "").strip()]
        elif stage := _stage(text):
            places[column] = stage
        elif text and text not in ("#", "1", "1.0"):  # the publisher's line numbers
            raise DamagedFileError(f"{where}: unknown column {text!r}")
    return places


def _date(value: Any) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    return dt.date(1899, 12, 30) + dt.timedelta(days=int(value)) if isinstance(value, (int, float)) and 30_000 < value < 60_000 else None


def _district(text: str) -> tuple[str | None, str | None, str | None]:
    """Office, two-digit district and term from cells such as ``01``, ``S - UNEXPIRED TERM`` and ``SUN``."""
    upper = text.upper()
    term = "unexpired" if "UN" in upper else "full" if "FULL" in upper else None
    if upper.startswith("S"):
        return "S", None, term
    if found := re.match(r"\d+", upper):
        return "H", found[0].zfill(2), term
    return ("H" if upper == "H" else None), None, term


@dataclass
class _Line:
    number: int
    kind: str
    cells: dict[str, str]
    date: dt.date | None
    votes: dict[str, dict[str, str]] = field(default_factory=dict)


def _count(text: str, where: str) -> tuple[Decimal | None, str | None]:
    """The votes, and the printed text where it says more: ``[81,325]`` is part of a sum, ``136*`` has a footnote, ``Unopposed`` is no number."""
    if not text:
        return None, None
    if _NUMBER.fullmatch(text):
        number = Decimal(text)
        if number != number.to_integral_value():
            raise DamagedFileError(f"{where}: {text} votes")
        return number.quantize(Decimal(1)), None
    found = _VOTES.fullmatch(text)
    return (Decimal(found[2].replace(",", "")) if found else None), text


def _share(text: str) -> tuple[Decimal | None, str | None]:
    try:
        return (Decimal(text), None) if text else (None, None)
    except InvalidOperation:
        return None, text


def _lines(rows: list[list[Any]], first: int, places: dict[int, str | tuple[str, str]]) -> Iterator[_Line]:
    """The lines that say something. A line of headings inside the sheet changes the meaning of the vote columns for its own contest."""
    changed: dict[int, tuple[str, str]] = {}
    contest: tuple[str, str] | None = None
    states: dict[str, str] = {}
    again_printed = False
    for number, row in enumerate(rows[first:], start=first + 1):
        cells: dict[str, str] = {}
        date, votes, inner = None, {}, {}
        for column, value in enumerate(row):
            place, text = places.get(column), _text(value)
            if not text or (place is None and column == 0):
                continue
            if place == "date" and (date := _date(value)):
                continue
            again = _inner(text)
            if isinstance(place, tuple) or column in changed or (again and place is None):
                votes[column] = text
                if again:
                    inner[column] = again
            elif place is None or place == "date":
                cells["notes"] = f"{cells['notes']}; {text}" if "notes" in cells else text
            else:
                assert isinstance(place, str)
                cells[place] = f"{cells[place]}; {text}" if place in cells else text
        if "state" in cells and "state_name" in cells:
            states[cells["state_name"].upper()] = cells["state"]
        elif cells.get("state_name", "").upper() in states:
            cells["state"] = states[cells["state_name"].upper()]
        here = (cells.get("state", ""), cells.get("district", ""))
        if here != contest and here != ("", ""):
            again_printed = again_printed and here[0] == (contest or here)[0]
            contest, changed = here, {}
        identity = cells.get("fec_id", "")
        long_text = len(identity) > 40 and not FEC_ID.match(identity)
        named = bool({"name", "last_name", "label"} & set(cells))
        if (inner and not named) or long_text or (not votes and not {"label", "party", "last_name", "first_name"} & set(cells)):
            texts = [identity] if long_text else []
            texts += [cells[key] for key in ("first_name", "name", "incumbent", "notes") if key in cells and cells[key] not in texts] + list(votes.values())
            for column, (stage, what) in inner.items():
                changed[column] = (stage, what)
                if what == "votes" and column + 1 not in inner and isinstance(places.get(column + 1), tuple):
                    changed[column + 1] = (stage, "share")
            if inner and "Final Round" in " ".join(votes.values()):
                changed.clear()  # the ordinary column holds the last round
            if found := re.search(r"Round (\d):$", " ".join(texts)):  # Connecticut 2012: later ballots, also in columns of their own above
                again_printed = True
                for column, place in places.items():
                    if isinstance(place, tuple) and place[0] == "convention_1":
                        changed[column] = (f"convention_{found[1]}", place[1])
            if texts:
                yield _Line(number, "note", {**{key: cells[key] for key in ("state", "district") if key in cells}, "notes": "; ".join(texts)}, date)
            continue
        if cells.get("party", "").startswith("Combined Parties"):
            cells["label"] = cells.pop("party")
        if not named and "state" not in cells:
            kind = "total" if votes else "note"  # sums below the table, and the key to the party labels
            if not votes:
                cells = {"notes": "; ".join(cells.values())}
        elif cells.get("label", "").startswith("Combined Parties"):
            kind = "combined"
        else:
            label = cells.get("label", "").upper()
            kind = "total" if "VOTES" in label or label.startswith("TOTAL") else "repeat" if again_printed else "candidate"
        line = _Line(number, kind, cells, date)
        for column, text in votes.items():
            place = changed.get(column) or places.get(column)
            if not isinstance(place, tuple):
                raise DamagedFileError(f"line {number}: {text!r} is in a column without a heading")
            if text.upper().startswith("COMBINED PARTIES"):
                line.kind, cells["label"] = "combined", text
                continue
            stage, what = place
            held = line.votes.setdefault(stage, {})
            if held.get(what, text) != text:
                raise DamagedFileError(f"line {number}: two values for {stage} {what}")
            held[what] = text
        yield line


def _inner(text: str) -> tuple[str, str] | None:
    """The round when a cell is a heading, such as ``UT/02 Primary Votes``, and not a value."""
    plain = re.sub(r"^[A-Z]{2}/\d+ ", "", text.upper()).replace("PARTY CONVENTIONS", "CONVENTION")
    return _stage(plain) if re.search(r"[A-Z]{4}", plain) else None


def _mark_parts(lines: list[_Line]) -> None:
    """A candidate of several parties has a line for each party, and in some years one for all together, which must not be added to them."""
    def who(line: _Line) -> tuple[str, ...]:
        return tuple(line.cells.get(key, "") for key in ("state", "district", "name"))

    def bracketed(line: _Line) -> bool:
        return any(value.get("votes", "").startswith("[") for value in line.votes.values())

    parts = {who(line) for line in lines if line.kind == "candidate" and bracketed(line)}
    for line in lines:
        if line.kind == "candidate" and who(line) in parts and not bracketed(line) and "/" in line.cells.get("party", ""):
            line.kind = "combined"


def _row(year: int, sheet: str, entry: int, contest: str, line: _Line) -> Row:
    cells = line.cells
    office, district, term = _district(cells.get("district", ""))
    if contest.startswith("president"):
        office = "P"
    identity = cells.get("fec_id", "")
    ids = tuple(dict.fromkeys(FEC_ID.findall(identity)))
    known = identity.lower() in ("", "n/a") or identity == ", ".join(ids)
    state = cells.get("state", "").upper()
    electoral = cells.get("electoral_votes", "")
    return "election_line", (
        year, sheet, entry, contest, line.kind, state if re.fullmatch(r"[A-Z]{2}", state) else None, office, district, term, cells.get("district"),
        ids or None, None if known else identity, *(cells.get(key) for key in ("name", "first_name", "last_name", "party", "incumbent", "label", "primary_winner", "general_winner")),
        int(float(electoral)) if _NUMBER.fullmatch(electoral) else None, line.date, cells.get("vacancy"), cells.get("notes"))


def _emit(year: int, sheet: str, contest: str, lines: list[_Line], where: str) -> Iterator[tuple[int, Row]]:
    for entry, line in enumerate(lines, start=1):
        yield line.number, _row(year, sheet, entry, contest, line)
        for stage, held in line.votes.items():
            votes, printed = _count(held.get("votes", ""), f"{where} line {line.number}")
            share, share_printed = _share(held.get("share", ""))
            yield line.number, ("election_vote", (year, sheet, entry, stage, votes, share, printed, share_printed))


def _matrix(rows: list[list[Any]]) -> list[_Line]:
    """The general election of 2024: a line for each state and a column for each candidate, named by last name only."""
    names = [_text(cell) for cell in rows[0]]
    if names[:4] != ["STATE", "ELECTORAL VOTES", "ELECTORAL VOTE: TRUMP (R)", "ELECTORAL VOTE: HARRIS (D)"] or "TOTAL VOTES" not in names:
        raise DamagedFileError("the table of the 2024 presidential election has another layout")
    electors = {"TRUMP": 2, "HARRIS": 3}
    lines: list[_Line] = []
    for number, row in enumerate(rows[1:], start=2):
        values = [_text(cell) for cell in row]
        if not any(values) or values[0] == "Percentage:":
            continue
        state = values[0].rstrip("*").strip()
        if not re.fullmatch(r"[A-Z]{2}|Total:", state):
            lines.append(_Line(number, "note", {"notes": "; ".join(value for value in values if value)}, None))
            continue
        for column, name in enumerate(names):
            if column < 4 or not name or not values[column]:
                continue
            total = name == "TOTAL VOTES"
            cells = {"state": state if len(state) == 2 else "", "label" if total else "last_name": "Total State Votes:" if total and len(state) == 2 else "Total All States:" if total else name}
            if not total and len(state) != 2:
                cells["label"] = "Total All States:"
            if name in electors and values[electors[name]]:
                cells["electoral_votes"] = values[electors[name]]
            lines.append(_Line(number, "total" if total or len(state) != 2 else "candidate", cells, dt.date(2024, 11, 5), {"general": {"votes": values[column]}}))
    return lines


def read_results(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    found = False
    for sheet, rows in _sheets(member):
        where, title = f"{member.name}, {sheet}", sheet.upper()
        if "PARTY LABELS" in title:
            yield from _parties(rows, year)
        elif title == "ENDNOTES":
            notes = [_Line(number, "note", {"notes": text}, None) for number, row in enumerate(rows, start=1) if (text := "; ".join(filter(None, map(_text, row))))]
            yield from _emit(year, sheet, "endnotes", notes, where)
        elif "PRES GE RESULTS" in title:
            yield from _emit(year, sheet, "president_general", _matrix(rows), where)
            found = True
        else:
            head = next((number for number, row in enumerate(rows[:12]) if any(_text(cell).upper().startswith("FEC ID") for cell in row)), None)
            if head is None:
                continue  # summary tables, dates and publication details
            contest = next((contest for word, contest in _CONTESTS if word in title), None)
            if contest is None:
                raise DamagedFileError(f"{where}: unknown kind of sheet")
            lines = list(_lines(rows, head + 1, _headings(rows[head], where)))
            if contest == "ballot":
                yield from _party_key(lines, year)
            _mark_parts(lines)
            yield from _emit(year, sheet, contest, lines, where)
            found = True
    if not found:
        raise DamagedFileError(f"{member.name}: no sheet with results")


def _parties(rows: list[list[Any]], year: int) -> Iterator[tuple[int, Row]]:
    """The guide to party labels: ``AIP = American Independent``."""
    seen: dict[str, str] = {}
    for number, row in enumerate(rows, start=1):
        cells = [_text(cell) for cell in row if _text(cell)]
        if len(cells) >= 3 and cells[1] == "=":
            code, name = cells[0], " ".join(cells[2:])
            if seen.setdefault(code, name) == name:
                yield number, ("election_party", (year, "", code, name))
            else:
                raise DamagedFileError(f"party {code} of {year} has two names")


def _party_key(lines: list[_Line], year: int) -> Iterator[tuple[int, Row]]:
    """The key below each ballot of 2024, whose labels differ by state."""
    state = next(line.cells["state"] for line in lines if "state" in line.cells)
    for line in lines:
        if line.kind == "note" and (found := re.fullmatch(r"(\S+) = (.+)", line.cells["notes"])):
            yield line.number, ("election_party", (year, state, found[1], found[2]))


def check_results(conn: Connection[Any], year: int) -> None:
    """Every state must have candidates. Statehood is not needed to elect a delegate, so the territories are not counted."""
    states = {row["state"] for row in conn.execute("SELECT DISTINCT state FROM fact.election_line WHERE year = %s AND kind = 'candidate'", (year,)).fetchall()}
    if len(states) < len(STATE_FIPS):
        raise IncompleteCoverageError(f"election results {year}: only {len(states)} states and territories")
