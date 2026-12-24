"""Reader for the Election Administration and Voting Survey: what each election office reports to the U.S. Election Assistance Commission.

A year has between 400 and 850 questions, and the same code can ask something else in another year. So an answer is a row (area, question,
answer) and ``fact.election_survey_item`` says what the question was. A blank cell is no row. The publisher's signs for a missing answer
become a reason, so that no total can include ``-999999``.
"""

from __future__ import annotations

import csv
import io
import re
import warnings
from collections import Counter
from collections.abc import Iterator
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member
from .census_files import STATE_POSTAL, IncompleteCoverageError

Row = tuple[str, tuple[Any, ...]]

ITEMS_FILE = Path(__file__).resolve().parents[3] / "inventory" / "election_survey_items.csv"
#: The national files, and the files some states sent later: Illinois and Kentucky for 2008, Illinois and Texas for 2010.
NATIONAL, STATE_FILE = 1, 2
#: Columns that say which office answered, in the words of each year. Everything else is a question.
_CODE = ("FIPSCode", "JurisID")
_NAME = ("Jurisdiction", "JurisName", "JurisdictionName", "Jurisdiction_Name")
_STATE = ("State_Abbr", "STATE_", "State")
_NOT_ASKED = {*_CODE, *_NAME, *_STATE, "STATE_NAME", "State_Full", "FIPS_CODE", "FIPS_2Digit", "PreferredOrder", "PK_ID", "ANSICode", "JURISDICTION_COUNT"}
_NUMBER = re.compile(r"-?(\d{1,3}(,\d{3})+|\d+)(\.\d*)?")  # 2016 prints whole numbers as "12."
_REASONS = {"data not available": "not_available", "not applicable": "not_applicable", "does not apply": "not_applicable", "valid skip": "skipped"}
_SIGNS = {-99: "not_available", -88: "not_applicable", -77: "skipped"}
#: Files of one state. Kentucky's holds only the sum of its counties.
_LATE_2008 = {"illinois_2008": "IL", "nvra data for kentucky": "KY"}
_CORRECTED_2010 = {"tx_2010": "TX", "il_2010": "IL"}


@cache
def items() -> dict[int, dict[str, tuple[str, str | None, str | None, int | None]]]:
    """Per year, by lower-case code: the code as printed, the question, the answers behind the codes, and how many offices answered it."""
    found: dict[int, dict[str, tuple[str, str | None, str | None, int | None]]] = {}
    with ITEMS_FILE.open(encoding="utf-8", newline="") as raw:
        for row in csv.DictReader(raw):
            found.setdefault(int(row["year"]), {})[row["item"].lower()] = (
                row["item"], row["title"] or None, row["answers"] or None, int(row["published_valid"]) if row["published_valid"] else None)
    return found


def survey_file(name: str) -> bool:
    return name.lower().endswith((".csv", ".xls", ".xlsx"))


def _sheets(member: Member) -> Iterator[list[list[Any]]]:
    if member.name.lower().endswith(".csv"):
        with member.open() as raw:
            content = raw.read()
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:  # 2016
            text = content.decode("cp1252")
        yield list(csv.reader(io.StringIO(text, newline="")))
        return
    with (member.archive.open("rb") if member.archive.suffix != ".zip" else member.open()) as raw:
        content = raw.read()
    if content[:2] == b"PK":  # also some files called .xls
        import openpyxl

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            for sheet in book.worksheets:
                yield [list(row) for row in sheet.iter_rows(values_only=True)]
            book.close()
    else:
        import xlrd

        for old in xlrd.open_workbook(file_contents=content).sheets():
            yield [old.row_values(number) for number in range(old.nrows)]


def _text(value: Any) -> str:
    """The cell as text, with the word ``None`` kept: some offices answer that, and an empty cell is really empty."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return " ".join(str(value).split())


def answer(text: str, year: int) -> tuple[Decimal | None, str | None, str | None]:
    """Number, reason for having none, and the printed text where the number or reason does not say it all."""
    plain = text.lower()
    sign, _, words = plain.partition(": ")
    if (reason := _REASONS.get(words if words and sign.lstrip("-").isdigit() else plain)) is not None:
        return None, reason, None
    if not _NUMBER.fullmatch(text):
        return None, None, text
    number = Decimal(text.replace(",", ""))
    if year >= 2018 and number in _SIGNS:
        return None, _SIGNS[int(number)], None
    whole = text.rstrip(".")
    if year < 2018 and re.fullmatch(r"-(9{5,}|8{5,})", whole):  # -999999 and -888888, with a digit too few or too many in 2016
        return None, "not_available" if whole[1] == "9" else "not_applicable", None if len(whole) == 7 else text
    if number <= -99_990 or (year == 2016 and number in (-8, -88)):  # -6666666 and the like: no code book explains them, and no count is so negative
        return None, "unexplained", text
    return number, None, None if str(number) == text else text


def _place(headings: list[str], names: tuple[str, ...]) -> int | None:
    return next((headings.index(name) for name in names if name in headings), None)


def _item(heading: str) -> str:
    return heading[1:] if re.match(r"Q[A-F]\d", heading) else heading


def _part(year: int, name: str, codes: list[str]) -> str:
    """The section of the questionnaire a file holds; since 2016 one file holds all."""
    if year >= 2016:
        return "all"
    if year == 2008 and (found := re.search(r"section([A-F]\d?i?)\.", name, re.IGNORECASE)):
        return found[1][0].upper() + found[1][1:]
    letters = {code[0] for code in codes}
    return letters.pop() if len(letters) == 1 else "all"


def read_survey(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    base = member.name.rsplit("/", 1)[-1].lower()
    known = items()[year]
    late = next((state for word, state in _LATE_2008.items() if year == 2008 and word in base), None)
    corrected = next((state for word, state in _CORRECTED_2010.items() if year == 2010 and base.startswith(word)), None)
    read = False
    for rows in _sheets(member):
        head, below = (_illinois(rows) if late == "IL" else _heading(rows))
        if head is None:
            continue
        read = True
        code, name, state, second = _place(head, _CODE), _place(head, _NAME), _place(head, _STATE), _place(head, ("FIPS_CODE",))
        questions: dict[int, str] = {}
        for column, heading in enumerate(head):
            if not heading or heading in _NOT_ASKED:
                continue
            item = _item(heading)
            if item.lower() not in known:
                if (late or corrected) and (item := _other_name(item, known)):
                    questions[column] = item
                    continue
                raise DamagedFileError(f"{member.name}: question {heading!r} is not in {ITEMS_FILE.name} for {year}")
            questions[column] = known[item.lower()][0]
        if twice := [item for item, n in Counter(questions.values()).items() if n > 1]:
            raise DamagedFileError(f"{member.name}: {twice[:3]} are in two columns")
        part, seen = _part(year, base, list(questions.values())), Counter[str]()
        edition = STATE_FILE if corrected or late else NATIONAL
        for line, row in enumerate(rows[below:], start=below + 1):
            cells = [_text(value) for value in row]
            area = _area(cells[code]) if code is not None else cells[name] if name is not None else late
            if not area or area.upper() == "TOTAL":
                continue  # empty lines, and the sums below a state's own file
            seen[area] += 1
            postal = corrected or late or (cells[state].upper() if state is not None else "")
            printed = cells[second] if second is not None else None
            yield line, ("election_survey_area", (
                year, edition, part, area, seen[area], postal, cells[name] if name is not None else None,
                *_geography(area, printed, postal), printed))
            for column, item in questions.items():
                if column < len(cells) and cells[column]:
                    yield line, ("election_survey_answer", (year, edition, area, seen[area], item, *answer(cells[column], year)))
        for item in questions.values():
            printed, title, answers, valid = known[item.lower()]
            yield 1, ("election_survey_item", (year, printed, title, answers, valid))
    if not read:
        raise DamagedFileError(f"{member.name}: no sheet with answers")


def _area(text: str) -> str:
    """The code of the office: ten digits, or five for the towns of Wisconsin since 2016. Some files lost the first zero."""
    text = text.rstrip(".")
    return text.zfill(10) if re.fullmatch(r"\d{9}", text) else text


def _geography(area: str, printed: str | None, state: str) -> tuple[str | None, str | None]:
    """County and town from the ten-digit code. In 2008 a second code says it where the first cannot, as in New Hampshire (``NH0001``).

    The first wins where both speak: the second confuses places that share a name, such as St. Louis County with the city.
    """
    county = town = None
    for code in (area, printed):
        if code and (found := re.fullmatch(r"(\d{2})(\d{3})(\d{5})", code)):
            county = county or (found[1] + found[2] if found[2] != "000" else None)
            town = town or (found[3] if found[3] != "00000" else None)
    return county, town or (area if state == "WI" and re.fullmatch(r"\d{5}", area) else None)


def _heading(rows: list[list[Any]]) -> tuple[list[str] | None, int]:
    for number, row in enumerate(rows[:5]):
        cells = [_text(value) for value in row]
        if any(name in cells for name in (*_CODE, "JURISDICTION_COUNT")):
            return cells, number + 1
    if any(_text(value) for row in rows for value in row):
        raise DamagedFileError("a sheet without a heading")
    return None, 0


def _illinois(rows: list[list[Any]]) -> tuple[list[str] | None, int]:
    """Illinois's file of 2008 is a form of its own. It uses one code for two columns, or none, so its columns are ``IL_01`` to ``IL_101``."""
    if len(rows) < 3:
        return None, 0
    if _text(rows[1][1]) != "(A5)" or len(rows[0]) != 102:
        raise DamagedFileError("Illinois 2008: another layout")
    return ["JurisName", *(f"IL_{number:02d}" for number in range(1, len(rows[0])))], 2


def _other_name(item: str, known: dict[str, Any]) -> str | None:
    """States' own files write ``A1Comments`` or ``A5Total`` for ``A1_Comment`` and ``A5_Total``."""
    plain = {re.sub(r"_|s$", "", code): entry[0] for code, entry in known.items()}
    return plain.get(re.sub(r"_|s$", "", item.lower()))


def check_survey(conn: Connection[Any], year: int) -> None:
    """Every state is there with its offices, and every question of the year has been read."""
    held = {row["state"] for row in conn.execute("SELECT DISTINCT state FROM fact.election_survey_area WHERE year = %s", (year,)).fetchall()}
    if missing := sorted(postal for postal in map(str.upper, STATE_POSTAL) if postal not in held):
        raise IncompleteCoverageError(f"election survey {year}: {len(missing)} states missing: {', '.join(missing)}")
    asked = {row["item"] for row in conn.execute("SELECT item FROM fact.election_survey_item WHERE year = %s", (year,)).fetchall()}
    if missing := sorted({entry[0] for entry in items()[year].values()} - asked):
        raise IncompleteCoverageError(f"election survey {year}: {len(missing)} questions were not read, such as {', '.join(missing[:5])}")
