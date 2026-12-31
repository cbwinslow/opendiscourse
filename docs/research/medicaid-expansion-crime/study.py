"""Medicaid expansion in 2014 and violent crime: the study behind ../2026-12-31-medicaid-expansion-and-crime.md.

Reads the database (read-only) when data.csv is missing, otherwise only data.csv; writes the CSV files
and figures beside itself.

    uv run --extra study python docs/research/medicaid-expansion-crime/study.py
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

import numpy as np

from opendiscourse_research import studykit as kit

HERE = Path(__file__).parent
DATA = HERE / "data.csv"

TREATED = "AZ AR CA CO CT DE DC HI IL IA KY MD MA MI MN NV NJ NM NY ND OH OR RI VT WA WV".split()
CONTROL = "AL FL GA KS MS SC TN TX WI WY".split()
LATE = "AK IN LA ME MT NH PA VA".split()
# Not expanded by the end of 2019 either; they did so from 2020 on, after the period studied here.
AFTER_2019 = "ID MO NE NC OK SD UT".split()
# States that covered many of these adults before 2014, as listed in the uninsured study.
EARLY = "CA CT DE DC MA MN NJ NY VT WA".split()
PLACES = {*TREATED, *CONTROL, *LATE, *AFTER_2019}
assert len(TREATED) == 26 and len(CONTROL) == 10 and len(LATE) == 8 and len(AFTER_2019) == 7
assert len(PLACES) == 51 and set(EARLY) <= set(TREATED)
YEARS = range(2008, 2020)
ADDED = " (added after the results)"

VIOLENT, PROPERTY = "violent_rate", "property_rate"
PRE = [2010, 2011, 2012, 2013]
POST = [2015, 2016, 2017, 2018, 2019]


def check_grid(held: set[tuple[str, str, int]]) -> None:
    """Stop unless every place has both measures in every year: a place that is absent would otherwise go unnoticed."""
    wanted = {(measure, place, year) for measure in (VIOLENT, PROPERTY) for place in PLACES for year in YEARS}
    if held != wanted:
        raise kit.StudyError(f"missing: {sorted(wanted - held)[:5]}; not expected: {sorted(held - wanted)[:5]}")


def fetch() -> None:
    """Read FBI UCR monthly state figures once and reduce them to yearly rates per 100,000."""
    rows: dict[tuple[str, str, int], dict] = defaultdict(dict)
    with kit.read_only(seconds=120) as db:
        for abbr, offense, month, count, population, covered, rate in db.execute(
            """select state_abbr, offense, period_month, offense_count, population,
                      participated_population, offense_rate
               from fact.fbi_crime_monthly
               where offense in ('violent-crime', 'property-crime')
                 and period_month between '2008-01-01' and '2019-12-01'"""
        ):
            rows[abbr, offense, month.year][month.month] = (count, population, covered, float(rate))
    check_grid({(VIOLENT if offense == "violent-crime" else PROPERTY, abbr, year) for abbr, offense, year in rows})
    out = []
    for (abbr, offense, year), months in sorted(rows.items()):
        if len(months) != 12:
            raise kit.StudyError(f"{abbr} {offense} {year} has {len(months)} months, not 12")
        counts = sum(c for c, _, _, _ in months.values())
        population = sum(p for _, p, _, _ in months.values()) / 12
        covered = sum(p for _, _, p, _ in months.values()) / 12
        if population <= 0 or covered <= 0 or counts < 0:
            raise kit.StudyError(f"{abbr} {offense} {year} has a bad count or population")
        rate = 100_000 * counts / covered
        # The publisher's monthly offense_rate is the count over the participated population; check the yearly
        # reconstruction against the 12 monthly figures (weighted mean of offense_rate by covered population).
        published = 12 * sum(r * p for _, _, p, r in months.values()) / sum(p for _, _, p, _ in months.values())
        if abs(rate - published) > 1.0:
            raise kit.StudyError(f"{abbr} {offense} {year}: yearly rate {rate:.2f} does not match monthly mean {published:.2f}")
        name = VIOLENT if offense == "violent-crime" else PROPERTY
        out.append((name, abbr, year, rate, population, covered))
    with DATA.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["measure", "state", "year", "value", "population", "participated_population"])
        writer.writerows(out)


def load() -> tuple[dict[str, dict[tuple[str, int], float]], dict[tuple[str, int], float]]:
    values: dict[str, dict[tuple[str, int], float]] = {VIOLENT: {}, PROPERTY: {}}
    population: dict[tuple[str, int], float] = {}
    with DATA.open(encoding="utf-8") as file:
        for row in csv.DictReader(file):
            values[row["measure"]][row["state"], int(row["year"])] = float(row["value"])
            population[row["state"], int(row["year"])] = float(row["population"])
    check_grid({(measure, *key) for measure, figures in values.items() for key in figures})
    return values, population


def main() -> None:
    if not DATA.exists():
        fetch()
    values, population = load()
    violent, property = values[VIOLENT], values[PROPERTY]
    covered_by = {}
    with DATA.open(encoding="utf-8") as file:
        for row in csv.DictReader(file):
            if row["measure"] == VIOLENT:
                covered_by[row["state"], int(row["year"])] = float(row["participated_population"]) / float(row["population"]) * 100
    treated, control = list(TREATED), list(CONTROL)

    def differ(measure: dict, name: str, after: list[int] = POST, before: list[int] = PRE, places: list[str] = treated, others: list[str] = control, **more) -> kit.Difference:
        return kit.compare(measure, places, others, after=after, before=before, name=name, **more)

    main_result = differ(violent, "Violent crime: 2015-2019 against 2010-2013")
    earlier = kit.before_start(violent, treated, control, years=[2009, 2010, 2011, 2012], base=2013)
    falsification = differ(violent, "Falsification, no expansion yet: 2011-2012 against 2008-2010", after=[2011, 2012], before=[2008, 2009, 2010])
    weights = {s: population[s, 2013] for s in [*treated, *control]}
    # Added after the main results were seen, to test the property-crime difference: the same checks for that outcome.
    property_earlier = kit.before_start(property, treated, control, years=[2009, 2010, 2011, 2012], base=2013)
    property_earlier = [kit.Difference("Property crime, before the start: " + r.name.split(": ")[-1] + ADDED, r.points, r.low, r.high, r.treated, r.control) for r in property_earlier]
    property_falsification = differ(property, "Property crime, falsification: 2011-2012 against 2008-2010" + ADDED, after=[2011, 2012], before=[2008, 2009, 2010])
    rows = [
        main_result,
        differ(violent, "Weighted by 2013 population", weights=weights),
        differ(violent, "Start average 2011-2013", before=[2011, 2012, 2013]),
        differ(violent, "Start average 2008-2013", before=[2008, 2009, 2010, 2011, 2012, 2013]),
        differ(violent, "Including 2014 in the after-period", after=[2014, 2015, 2016, 2017, 2018, 2019]),
        differ(property, "Property crime (second outcome)"),
        property_falsification,
        *property_earlier,
        differ(violent, "Without the District of Columbia", places=[s for s in treated if s != "DC"]),
        falsification,
        *earlier,
        # Added in review: the seven other states that had not expanded by 2019, and the states that covered many adults early.
        differ(violent, "Violent crime, with the 7 states that expanded from 2020 on" + ADDED, others=[*control, *AFTER_2019]),
        differ(property, "Property crime, with the 7 states that expanded from 2020 on" + ADDED, others=[*control, *AFTER_2019]),
        differ(violent, "Violent crime, without 10 places that covered many adults before 2014" + ADDED, places=[s for s in treated if s not in EARLY]),
        differ(property, "Property crime, without 10 places that covered many adults before 2014" + ADDED, places=[s for s in treated if s not in EARLY]),
    ]
    kit.write_results(HERE / "results.csv", rows)
    for row in rows:
        print(f"{row.name:96} {row.points:6.2f}  {row.low:6.2f} to {row.high:5.2f}")
    print("one state left out:", [round(x, 2) for x in kit.leave_one_out(violent, treated, control, after=POST, before=PRE)])
    for name, group in (("expanded", treated), ("never", control)):
        print(name, "2010-13 %.1f -> 2015-19 %.1f" % (
            np.mean([np.mean([violent[s, y] for y in PRE]) for s in group]),
            np.mean([np.mean([violent[s, y] for y in POST]) for s in group])))
    for name, group in (("expanded", treated), ("never", control)):
        print(name, "coverage 2010-13 %.1f -> 2015-19 %.1f" % (
            np.mean([np.mean([covered_by[s, y] for y in PRE]) for s in group]),
            np.mean([np.mean([covered_by[s, y] for y in POST]) for s in group])))
    print("change expanded %.2f, never %.2f" % (
        np.mean([np.mean([violent[s, y] for y in POST]) - np.mean([violent[s, y] for y in PRE]) for s in treated]),
        np.mean([np.mean([violent[s, y] for y in POST]) - np.mean([violent[s, y] for y in PRE]) for s in control])))

    for name, group in (("expanded", treated), ("never", control)):
        shares = [100 * sum(covered_by[s, y] / 100 * population[s, y] for s in group for y in span) / sum(population[s, y] for s in group for y in span) for span in (PRE, POST)]
        print(name, "coverage weighted by residents 2010-13 {:.1f} -> 2015-19 {:.1f}".format(*shares))

    print("residents of the 51 places, millions:", {y: round(sum(population[s, y] for s in PLACES) / 1e6, 1) for y in YEARS})

    years = list(YEARS)
    line = [differ(violent, "", after=[y], before=PRE) for y in years]
    note = "25 states and D.C. that expanded in 2014 against 10 that had not by the end of 2024. Shaded: from 2014. Bars: 95% range. Source: FBI UCR."
    drawing, axis = kit.figure("Violent crime where Medicaid expanded in 2014, against 10 states without",
                               note, ylabel="Difference from 2010-2013, per 100,000")
    start = years.index(2014) - 0.5
    axis.axvspan(start, len(years) - 0.5, color="#f3e3d3", zorder=0)
    kit.draw_differences(axis, range(len(line)), line)
    axis.set_xticks(range(len(line)), [str(y) for y in years])
    axis.annotate("Expansion\nstarts", (start + 0.1, 0.97), xycoords=("data", "axes fraction"), ha="left", va="top", fontsize=8, color=kit.ORANGE)
    kit.save(drawing, HERE / "difference_by_year.png")

    drawing, axis = kit.figure("Before the expansion and after", "2009 to 2012: each year against 2013 alone. 2015-19: against the 2010-2013 average. Bars: 95% range. Source: FBI UCR.",
                               ylabel="Difference in violent crime rate, per 100,000")
    points = [*earlier, main_result]
    kit.draw_differences(axis, range(len(points)), points)
    axis.set_xticks(range(len(points)), ["2009\nvs 2013", "2010\nvs 2013", "2011\nvs 2013", "2012\nvs 2013", "2015-19\nvs 2010-13"])
    kit.save(drawing, HERE / "before_and_after.png")


if __name__ == "__main__":
    main()
