"""Tools shared by the studies in ``docs/research/``: compare places with and without a policy, and draw the result.

Install with ``uv sync --extra study``. The method is the plain one: the mean change of the places with the policy minus
the mean change of the places without it. The range comes from drawing the places again and again, with replacement and
separately in the two groups. It answers "would other places like these give a similar number?", and nothing more. It is
only fair if the two groups moved alike before the policy, which ``before_start`` shows.

``values`` is always ``{(place, period): number}``. Nothing is filled in: a value that a comparison needs and does not
find stops the study, because a place left out without a word changes the answer.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import psycopg

from .config import settings

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

DRAWS = 2000
FEWEST = 5  # with fewer places in a group the range of the draws is too narrow to be shown
BLUE, ORANGE, GREY = "#2a6fbb", "#c8611a", "#6b7280"

Values = Mapping[tuple[Any, int], float | None]


class StudyError(ValueError):
    """The data cannot carry the comparison that was asked for."""


@dataclass(frozen=True)
class Difference:
    """Mean change of the treated places minus that of the others, with the middle 95% of the draws."""

    name: str
    points: float
    low: float
    high: float
    treated: int
    control: int


def read_only(*, seconds: int = 60) -> psycopg.Connection:
    """A connection that cannot change the database. Every read is its own transaction, so locks do not add up."""
    return psycopg.connect(settings.database_url, autocommit=True, options=f"-c default_transaction_read_only=on -c statement_timeout={seconds * 1000}")


def _changes(values: Values, places: Sequence[Any], after: Sequence[int], before: Sequence[int]) -> np.ndarray:
    if not after or not before:
        raise StudyError("no years to compare: the list before or after the start is empty")
    missing = [(p, y) for p in places for y in (*after, *before) if values.get((p, y)) is None or not np.isfinite(values[p, y])]  # type: ignore[arg-type]
    if missing:
        raise StudyError(f"{len(missing)} values are missing, the first for {missing[0][0]} in {missing[0][1]}")
    return np.array([np.mean([values[p, y] for y in after]) - np.mean([values[p, y] for y in before]) for p in places])  # type: ignore[misc]


def _check_groups(treated: Sequence[Any], control: Sequence[Any]) -> None:
    for name, group in (("with the policy", treated), ("without it", control)):
        if len(set(group)) != len(group):
            raise StudyError(f"a place is listed twice in the group {name}")
        if len(group) < FEWEST:
            raise StudyError(f"only {len(group)} places in the group {name}; a range needs at least {FEWEST}")
    if both := sorted(set(treated) & set(control)):
        raise StudyError(f"in both groups: {both}")


def _weights(weights: Mapping[Any, float] | None, places: Sequence[Any]) -> np.ndarray:
    if weights is None:
        return np.ones(len(places))
    if bad := [p for p in places if not 0 < (weights.get(p) or 0) < np.inf]:
        raise StudyError(f"no usable weight (a number above zero) for {bad[0]}")
    return np.array([weights[p] for p in places], float)


def compare(
    values: Values,
    treated: Sequence[Any],
    control: Sequence[Any],
    *,
    after: Sequence[int],
    before: Sequence[int],
    weights: Mapping[Any, float] | None = None,
    name: str = "",
    draws: int = DRAWS,
    seed: int = 1,
) -> Difference:
    """Compare the change from ``before`` to ``after`` (the average of each) between the two groups.

    Every place counts once, or by ``weights``, one fixed number for each place.
    """
    _check_groups(treated, control)
    a, b = _changes(values, treated, after, before), _changes(values, control, after, before)
    wa, wb = _weights(weights, treated), _weights(weights, control)
    random = np.random.default_rng(seed)
    ia, ib = random.integers(0, len(a), (draws, len(a))), random.integers(0, len(b), (draws, len(b)))
    drawn = (a[ia] * wa[ia]).sum(1) / wa[ia].sum(1) - (b[ib] * wb[ib]).sum(1) / wb[ib].sum(1)
    low, high = np.percentile(drawn, [2.5, 97.5])
    return Difference(name, float(np.average(a, weights=wa) - np.average(b, weights=wb)), float(low), float(high), len(a), len(b))


def before_start(values: Values, treated: Sequence[Any], control: Sequence[Any], *, years: Iterable[int], base: int, **options: Any) -> list[Difference]:
    """The same comparison for years before the policy, each against ``base``. A clear difference here speaks against the main result."""
    return [compare(values, treated, control, after=[year], before=[base], name=f"Before the start: {year} against {base}", **options) for year in years]


def leave_one_out(values: Values, treated: Sequence[Any], control: Sequence[Any], *, after: Sequence[int], before: Sequence[int]) -> tuple[float, float]:
    """The lowest and highest difference when one place, whichever it is, is left out."""
    _check_groups(treated, control)
    a, b = _changes(values, treated, after, before), _changes(values, control, after, before)
    results = [np.delete(a, i).mean() - b.mean() for i in range(len(a))] + [a.mean() - np.delete(b, i).mean() for i in range(len(b))]
    return float(min(results)), float(max(results))


def by_years_since(
    values: Values,
    cohorts: Mapping[int, Sequence[Any]],
    control: Sequence[Any],
    *,
    span: Iterable[int],
    years: tuple[int, int],
    name: str = "All groups",
    draws: int = DRAWS,
    seed: int = 1,
) -> list[Difference]:
    """Groups that started in different years, each compared from the year before its start and averaged over places.

    ``cohorts`` maps the first year to its places; ``years`` are the first and last year with data. A place that starts later
    never serves as a comparison. All places are drawn together, whatever their start year. Drawn within each year, a year with a
    single place would never vary, and with 15 such years a "95%" range held the truth in 16% of trials. The number of places falls with the distance, because late groups have fewer years.
    """
    _check_groups([p for places in cohorts.values() for p in places], control)
    drawn_control = np.random.default_rng(seed).integers(0, len(control), (draws, len(control)))
    out = []
    for distance in span:
        label = f"{name}: {distance:+d} years"
        if distance == -1:  # the year that the others are measured from
            out.append(Difference(label, 0.0, 0.0, 0.0, 0, len(control)))
            continue
        own, others, group = [], [], []  # the change of each place, and for each start year the drawn change of the others
        point = 0.0
        for start, places in cohorts.items():
            if start - 1 < years[0] or not years[0] <= start + distance <= years[1]:
                continue
            a, b = _changes(values, places, [start + distance], [start - 1]), _changes(values, control, [start + distance], [start - 1])
            point += len(a) * (a.mean() - b.mean())
            own.append(a)
            group += [len(others)] * len(a)
            others.append(b[drawn_control].mean(1))
        total = len(group)
        if total < FEWEST:
            raise StudyError(f"only {total} places have data {distance:+d} years from their start; a range needs at least {FEWEST}, so shorten the span")
        picked = np.random.default_rng([seed, distance + 10_000]).integers(0, total, (draws, total))
        drawn = np.concatenate(own)[picked].mean(1) - np.stack(others, 1)[np.arange(draws)[:, None], np.array(group)[picked]].mean(1)
        low, high = np.percentile(drawn, [2.5, 97.5])
        out.append(Difference(label, float(point / total), float(low), float(high), total, len(control)))
    return out


def write_results(path: Path, rows: Iterable[Difference]) -> None:
    """Write the comparisons as a table, two decimals, in the order given."""
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["comparison", "difference", "low_95", "high_95", "places_with", "places_without"])
        writer.writerows([r.name, f"{r.points:.2f}", f"{r.low:.2f}", f"{r.high:.2f}", r.treated, r.control] for r in rows)


def figure(title: str, note: str, *, ylabel: str) -> tuple[Figure, Axes]:
    """An empty figure in the style of all studies. ``note`` stands below it: who is counted, and the source."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    drawing, axis = plt.subplots(figsize=(8, 4.6), dpi=150)
    axis.set_title(title, loc="left", weight="bold")
    axis.set_ylabel(ylabel)
    axis.spines[["top", "right"]].set_visible(False)
    axis.grid(axis="y", color="#e5e7eb", linewidth=0.8)
    axis.set_axisbelow(True)
    drawing.text(0.01, 0.01, note, fontsize=7.5, color=GREY)
    return drawing, axis


def draw_differences(axis: Axes, positions: Sequence[float], rows: Sequence[Difference]) -> None:
    """Draw differences as points with their ranges, and a line at zero."""
    axis.axhline(0, color=GREY, linewidth=1)
    axis.vlines(positions, [r.low for r in rows], [r.high for r in rows], color=BLUE, linewidth=2, alpha=0.45)
    axis.plot(positions, [r.points for r in rows], "o", color=BLUE, markersize=6)


def save(drawing: Figure, path: Path) -> None:
    """Write the figure with room for its note, and free its memory."""
    import matplotlib.pyplot as plt

    drawing.tight_layout(rect=(0, 0.03, 1, 1))
    drawing.savefig(path)
    plt.close(drawing)
