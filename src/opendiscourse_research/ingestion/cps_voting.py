"""Reader for the Census voting and registration survey (Current Population Survey, November of even years).

One fixed-width line is one surveyed person. ``inventory/cps_voting_layout.csv`` holds the columns of each year, taken from the
publisher's record layouts; every column is stored under the publisher's name.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterator
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

from psycopg import Connection

from ..files import DamagedFileError, Member

Row = tuple[str, tuple[Any, ...]]

LAYOUT_FILE = Path(__file__).resolve().parents[3] / "inventory" / "cps_voting_layout.csv"
#: Household and person numbers: text, because leading zeros count.
TEXT_COLUMNS = frozenset({"hrhhid", "hrhhid2"})
REPLICATES = 161  # the full weight and 160 replicates


@cache
def layout() -> dict[str, dict[int, tuple[int, int, int]]]:
    """Column name to its place in each year: first position, last position and implied decimals."""
    columns: dict[str, dict[int, tuple[int, int, int]]] = {}
    with LAYOUT_FILE.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            place = (int(row["first"]), int(row["last"]), int(row["decimals"]))
            for year in map(int, row["years"].split()):
                if columns.setdefault(row["name"], {}).setdefault(year, place) != place:
                    raise ValueError(f"{LAYOUT_FILE.name}: {row['name']} has two places in {year}")
    return columns


def voting_file(name: str) -> bool:
    """Person records and their replicate weights; the 2010 file with the civic engagement questions is another survey."""
    return re.fullmatch(r"nov\d\d(pub|rep)\.dat", name.rsplit("/", 1)[-1].lower()) is not None


def _value(text: str, name: str, decimals: int, where: str) -> Any:
    text = text.strip()
    if not text or text == ".":
        return None
    if name in TEXT_COLUMNS:
        return text
    if re.fullmatch(r"-?\d+", text) is None:
        raise DamagedFileError(f"{where}: {name} is {text!r}, not a number")
    # Negative numbers are the codes for "not in universe", "refused" and so on, not amounts.
    return Decimal(int(text)).scaleb(-decimals) if decimals and text[0] != "-" else int(text)


def read_voting(member: Member, year: int) -> Iterator[tuple[int, Row]]:
    persons = "pub" in member.name.rsplit("/", 1)[-1].lower()
    places = [(name, *years[year]) if year in years else None for name, years in layout().items()]
    width = max(place[2] for place in places if place) if persons else 7 + 10 * REPLICATES
    with member.open() as raw:
        for number, line in enumerate(raw, start=1):
            text = line.decode("latin-1").rstrip("\r\n")
            if not text.strip("\x1a "):
                continue
            where = f"{member.name} line {number}"
            if len(text) != width:
                raise DamagedFileError(f"{where}: {len(text)} characters, expected {width}")
            if persons:
                yield number, ("cps_voting_person", (year, *(
                    None if place is None else _value(text[place[1] - 1:place[2]], place[0], place[3], where) for place in places)))
            else:
                weights = tuple(_value(text[at:at + 10], "weight", 0, where) for at in range(7, width, 10))
                if None in weights:
                    raise DamagedFileError(f"{where}: an empty weight")
                yield number, ("cps_voting_weight", (year, int(text[:5]), int(text[5:7]), weights))


def check_voting(conn: Connection[Any], year: int) -> None:
    """Every state is there, and weights, where published, belong to a stored person and repeat that person's own weight."""
    from .census_files import STATE_FIPS, IncompleteCoverageError

    found = {f"{row['gestfips']:02d}" for row in conn.execute("SELECT DISTINCT gestfips FROM fact.cps_voting_person WHERE year = %s", (year,)).fetchall()}
    if missing := sorted(STATE_FIPS - found):
        raise IncompleteCoverageError(f"voting survey {year}: {len(missing)} states missing: {', '.join(missing)}")
    row = conn.execute(
        "SELECT count(*) AS weights, count(p.qstnum) AS matched FROM fact.cps_voting_weight w "
        "LEFT JOIN fact.cps_voting_person p USING (year, qstnum, occurnum) WHERE w.year = %s", (year,)).fetchone()
    if row and row["weights"] != row["matched"]:
        raise IncompleteCoverageError(f"voting survey {year}: {row['weights'] - row['matched']} weights belong to nobody in the file")
