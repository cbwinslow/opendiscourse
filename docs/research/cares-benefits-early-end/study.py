"""Ending federal unemployment benefits early, June 2021: the study behind ../2026-12-31-cares-benefits-early-end.md.

Reads the database (read-only) when data.csv is missing, otherwise only data.csv; writes the CSV files and figures beside itself.

    uv run --extra study python docs/research/cares-benefits-early-end/study.py
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np

from opendiscourse_research import studykit as kit

HERE = Path(__file__).parent
DATA = HERE / "data.csv"
EARLY = dict(zip("AL AR GA ID IA MS MO MT NE NH ND OK SC SD TX UT WV WY".split(), "01 05 13 16 19 28 29 30 31 33 38 40 45 46 48 49 54 56".split(), strict=True))
LEFT_OUT = dict(zip("AK AZ FL IN LA MD OH TN".split(), "02 04 12 18 22 24 39 47".split(), strict=True))
KEPT = dict(zip("CA CO CT DE DC HI IL KS KY ME MA MI MN NV NJ NM NY NC OR PA RI VT VA WA WI".split(),
                "06 08 09 10 11 15 17 20 21 23 25 26 27 32 34 35 36 37 41 42 44 50 51 53 55".split(), strict=True))
assert (len(EARLY), len(KEPT), len(LEFT_OUT), len({*EARLY.values(), *KEPT.values(), *LEFT_OUT.values()})) == (18, 25, 8, 51)
PLACES = {**EARLY, **KEPT, **LEFT_OUT}
OTHER_YEARS = (2018, 2019, 2022, 2023, 2024)
JOBS, LEISURE, UNEMPLOYED, WORKING = "jobs", "leisure_jobs", "unemployment_rate", "employed_share"


def month(year: int, number: int) -> int:
    return year * 12 + number


def fetch() -> None:
    """Read each series once. The series number can change when a survey is loaded again, so it is looked up by ID."""
    wanted = {f"SMS{fips}00000{industry}01": (state, name) for state, fips in PLACES.items() for industry, name in (("00000000", JOBS), ("70000000", LEISURE))}
    rows = []
    with kit.read_only() as db:
        found = dict(db.execute("SELECT series_no, series_id FROM fact.bls_series WHERE series_no >= 60000000000 AND series_no < 61000000000 AND series_id = ANY(%s)",
                                (list(wanted),)).fetchall())
        if len(found) != len(wanted):
            raise kit.StudyError(f"{len(wanted) - len(found)} job series are missing")
        for number, year, period, value in db.execute(
                "SELECT series_no, year, period, value FROM fact.bls_value WHERE series_no >= 60000000000 AND series_no < 61000000000 AND series_no = ANY(%s) AND year BETWEEN 2017 AND 2024 AND period BETWEEN 'M01' AND 'M12'", (list(found),)):
            state, name = wanted[found[number]]
            rows.append((name, state, year, int(period[1:]), value))
        areas = {f"ST{fips}00000000000": state for state, fips in PLACES.items()}
        for area, year, number, rate, share in db.execute(
                "SELECT area_code, year, month, unemployment_rate, employment_ratio FROM fact.local_unemployment WHERE area_code = ANY(%s) AND seasonally_adjusted AND year BETWEEN 2017 AND 2024",
                (list(areas),)):
            rows += [(UNEMPLOYED, areas[area], year, number, rate), (WORKING, areas[area], year, number, share)]
    with DATA.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["measure", "state", "year", "month", "value"])
        writer.writerows(sorted(rows))


def load() -> dict[str, dict[tuple[str, int], float]]:
    values: dict[str, dict[tuple[str, int], float]] = {name: {} for name in (JOBS, LEISURE, UNEMPLOYED, WORKING)}
    with DATA.open(encoding="utf-8") as file:
        for row in csv.DictReader(file):
            if row["value"]:
                number = float(row["value"])
                key = row["state"], month(int(row["year"]), int(row["month"]))
                values[row["measure"]][key] = 100 * math.log(number) if row["measure"] in (JOBS, LEISURE) else number
    return values


def adjusted(values: dict, early: list[str], kept: list[str]) -> kit.Difference:
    """The main difference at an equal April 2021 gap to February 2020 (a straight line through all places)."""
    places = [*early, *kept]
    change = np.array([np.mean([values[p, month(2021, m)] for m in (7, 8)]) - values[p, month(2021, 4)] for p in places])
    gap = np.array([values[p, month(2021, 4)] - values[p, month(2020, 2)] for p in places])
    marker = np.array([1.0] * len(early) + [0.0] * len(kept))

    def effect(rows: np.ndarray) -> float:
        return float(np.linalg.lstsq(np.column_stack([np.ones(len(rows)), marker[rows], gap[rows]]), change[rows], rcond=None)[0][1])

    random = np.random.default_rng(1)
    drawn = [effect(np.concatenate([random.integers(0, len(early), len(early)), len(early) + random.integers(0, len(kept), len(kept))])) for _ in range(kit.DRAWS)]
    low, high = np.percentile(drawn, [2.5, 97.5])
    return kit.Difference("Jobs, at an equal gap to February 2020", effect(np.arange(len(places))), float(low), float(high), len(early), len(kept))


def main() -> None:
    if not DATA.exists():
        fetch()
    data, early, kept = load(), list(EARLY), list(KEPT)
    jobs, april = data[JOBS], month(2021, 4)
    summer = [month(2021, 7), month(2021, 8)]
    size = {p: math.exp(jobs[p, april] / 100) for p in PLACES}

    def differ(measure: str, name: str, after: list[int] = summer, before: int = april, **more) -> kit.Difference:
        return kit.compare(data[measure], early, kept, after=after, before=[before], name=name, **more)

    main_result = differ(JOBS, "Jobs: July and August 2021 against April 2021")
    earlier = [differ(JOBS, f"Before: {m // 12 if m % 12 else m // 12 - 1}-{(m - 1) % 12 + 1:02d} against April 2021", [m]) for m in range(month(2020, 10), april)]
    others = [differ(JOBS, f"Same months of {y}, nothing ended", [month(y, 7), month(y, 8)], month(y, 4)) for y in OTHER_YEARS]
    rows = [main_result, *earlier, *others, adjusted(jobs, early, kept), differ(JOBS, "Jobs, places weighted by jobs", weights=size),
            differ(JOBS, "After the end everywhere: October to December 2021", [month(2021, m) for m in (10, 11, 12)]),
            differ(LEISURE, "Leisure and hospitality jobs"), differ(UNEMPLOYED, "Unemployment rate, points"), differ(WORKING, "Share of people employed, points")]
    kit.write_results(HERE / "results.csv", rows)
    for row in rows:
        print(f"{row.name:58} {row.points:6.2f}  {row.low:6.2f} to {row.high:5.2f}")
    print("one place left out:", [round(x, 2) for x in kit.leave_one_out(jobs, early, kept, after=summer, before=[april])])
    for name, group in (("early", early), ("kept", kept)):
        print(name, "change %.2f" % np.mean([np.mean([jobs[p, m] for m in summer]) - jobs[p, april] for p in group]),
              "gap April %.2f" % np.mean([jobs[p, april] - jobs[p, month(2020, 2)] for p in group]), "jobs %.0f thousand" % sum(size[p] for p in group))

    span = range(month(2020, 10), month(2021, 12) + 1)
    line = [differ(JOBS, "", [m]) if m != april else kit.Difference("", 0, 0, 0, 18, 25) for m in span]
    note = "18 states that ended the programs in June 2021 against 24 states and D.C. Bars: 95% range. Source: Bureau of Labor Statistics."
    drawing, axis = kit.figure("Jobs in the states that ended benefits early, compared with the others", note, ylabel="Difference in job growth since April 2021, %")
    axis.axvspan(8, 10.9, color="#f3e3d3", zorder=0)
    kit.draw_differences(axis, range(len(line)), line)
    axis.set_xticks(range(len(line)), [f"{(m - 1) % 12 + 1}/{(m - 1) // 12 % 100}" for m in span])
    axis.annotate("Ended in the 18 states,\nstill paid in the others", (9.45, 0.97), xycoords=("data", "axes fraction"), ha="center", va="top", fontsize=8, color=kit.ORANGE)
    kit.save(drawing, HERE / "difference_by_month.png")

    ordered = sorted([*others, main_result], key=lambda r: r.name if r is not main_result else "Same months of 2021")
    drawing, axis = kit.figure("The same comparison in years when nothing ended", "April to July and August of each year; same two groups of states. Source: Bureau of Labor Statistics.", ylabel="Difference in job growth, %")
    kit.draw_differences(axis, range(len(ordered)), ordered)
    spot = ordered.index(main_result)
    axis.plot([spot], [main_result.points], "o", color=kit.ORANGE, markersize=8)
    axis.set_xticks(range(len(ordered)), ["2018", "2019", "2021", "2022", "2023", "2024"])
    kit.save(drawing, HERE / "other_years.png")


if __name__ == "__main__":
    main()
