"""Repair rows of a delimited file that hold more values than the file has columns.

Some publishers leave their own delimiter inside a value (a contact name typed as
``RAY<tab>SHELTON``). Reading by position then puts every later value under the next
column's name. A row is repaired by trying every way of joining neighbouring pieces
and keeping only the ways in which each column still holds the kind of value it holds
in all the normal rows of the same file. A column is filled only when every remaining
way gives it the same value; the others are reported, never guessed.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

# From strictest to loosest: the first shape that every normal value fits is used.
SHAPES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("yes_no", re.compile(r"yes|no", re.IGNORECASE)),
    ("letter", re.compile(r"[A-Z]")),
    ("two_letters", re.compile(r"[A-Z]{2}")),
    ("date", re.compile(r"\d{4}-\d{2}-\d{2}")),
    ("number", re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:[Ee][-+]?\d+)?")),
    ("email", re.compile(r"[^@\s]+@[^@\s]+")),
)
BLANK = re.compile(r"")
MIN_VALUES = 1000
MAX_EXTRA = 25


@dataclass(frozen=True)
class Shape:
    """What a column holds in every normal row: a kind of value (or any), and whether it may be blank."""

    pattern: re.Pattern[str] | None = None
    may_be_blank: bool = True

    def fits(self, value: str) -> bool:
        """Say whether ``value`` could stand in this column."""
        if not value:
            return self.may_be_blank
        return self.pattern is None or self.pattern.fullmatch(value) is not None


@dataclass(frozen=True)
class Placement:
    """Values by column; ``None`` where the value could not be decided."""

    values: list[str | None]
    undecided: list[int]

    @property
    def status(self) -> str:
        """``repaired``, ``partly repaired`` or ``not repaired``."""
        if not self.undecided:
            return "repaired"
        return "partly repaired" if len(self.undecided) < len(self.values) else "not repaired"


def learn_shapes(
    rows: Iterable[Sequence[str]], width: int, *, named: int, min_values: int = MIN_VALUES
) -> list[Shape]:
    """Find what every value of each column has in common, over the normal rows.

    One value that does not fit removes the kind of value, and a column with fewer than
    ``min_values`` values gets none. A column that is never blank must stay filled. Columns
    after the ``named`` ones have no header and must be blank, unless a normal row fills them.
    """
    possible = [list(SHAPES) for _ in range(width)]
    counts = [0] * width
    total = 0
    for row in rows:
        total += 1
        for col, field in enumerate(row):
            if not field or not (value := field.strip()):
                continue
            counts[col] += 1
            left = possible[col]
            if left and not left[0][1].fullmatch(value):
                left[:] = [shape for shape in left if shape[1].fullmatch(value)]
    shapes: list[Shape] = []
    for col, count in enumerate(counts):
        if col >= named and not count:
            shapes.append(Shape(BLANK))
        elif count < min_values:
            shapes.append(Shape())
        else:
            shapes.append(Shape(possible[col][0][1] if possible[col] else None, may_be_blank=count < total))
    return shapes


def place(fields: Sequence[str], shapes: Sequence[Shape]) -> Placement:
    """Fit ``fields`` (more of them than columns) into the columns described by ``shapes``."""
    width = len(shapes)
    extra = len(fields) - width
    nothing = Placement([None] * width, list(range(width)))
    if extra < 0:
        raise ValueError("place() is for rows with more values than columns")
    if extra > MAX_EXTRA:
        return nothing
    pieces = [field.strip() for field in fields]

    def joined(col: int, used: int, more: int) -> str | None:
        start = col + used
        value = " ".join(piece for piece in pieces[start : start + more + 1] if piece)
        return value if shapes[col].fits(value) else None

    # ends[col][used]: columns from ``col`` on can be filled when ``used`` extras are already spent.
    ends = [[False] * (extra + 1) for _ in range(width + 1)]
    ends[width][extra] = True
    for col in range(width - 1, -1, -1):
        for used in range(extra + 1):
            ends[col][used] = any(
                ends[col + 1][used + more] and joined(col, used, more) is not None
                for more in range(extra - used + 1)
            )
    if not ends[0][0]:
        return nothing
    values: list[str | None] = []
    undecided: list[int] = []
    reachable = {0}
    for col in range(width):
        found: set[str] = set()
        following: set[int] = set()
        for used in reachable:
            for more in range(extra - used + 1):
                if ends[col + 1][used + more]:
                    value = joined(col, used, more)
                    if value is not None:
                        found.add(value)
                        following.add(used + more)
        reachable = following
        if len(found) == 1:
            values.append(found.pop())
        else:
            values.append(None)
            undecided.append(col)
    return Placement(values, undecided)
