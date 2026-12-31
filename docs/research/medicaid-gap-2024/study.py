"""Two open questions of the Medicaid study: the study behind ../2026-12-31-medicaid-gap-2024.md.

Reads the database (read-only) when data.csv is missing, otherwise only data.csv; writes the CSV files and figures beside itself.

    uv run --extra study python docs/research/medicaid-gap-2024/study.py
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

import numpy as np

from opendiscourse_research import studykit as kit

HERE = Path(__file__).parent
DATA = HERE / "data.csv"
TABLES = {"C27016": "insured", "C27017": "private", "C27018": "public"}
SURVEYS = (2013, 2015, 2016, 2017, 2018, 2019, 2021, 2022, 2023, 2024)
BANDS = {"Under 1.00": "under 100", "Under 1.38": "under 138", "1.00 to 1.37": "100-137", "1.38 to 1.99": "138-199", "2.00 to 3.99": "200-399", "4.00": "400 and over"}
EARLY_COVER = {"06", "09", "10", "11", "25", "27", "34", "36", "50", "53"}
WISCONSIN = "55"
DRAWN = ("under 100", "100-137", "138-199", "200-399")
WIDE = ("under 138", "138-199", "200-399")


def groups() -> tuple[list[str], list[str]]:
    with (HERE.parent / "medicaid-expansion" / "expansion_dates.csv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    expanded, never = [r["state_fips"] for r in rows if r["first_year_counted"] == "2014"], [r["state_fips"] for r in rows if not r["first_year_counted"]]
    if (len(expanded), len(never)) != (26, 10):
        raise kit.StudyError(f"the first study had 26 and 10 states, this file has {len(expanded)} and {len(never)}")
    return expanded, never


def fetch(states: set[str]) -> None:
    """People of 19 (or 18) to 64 with and without each kind of insurance, by band. A missing estimate stays empty."""
    rows = []
    with kit.read_only() as db:
        for table, kind in TABLES.items():
            for year in SURVEYS:
                fields = db.execute(
                    """SELECT f.position, f.label FROM fact.acs_area_field f JOIN fact.acs_area_table t USING (table_key)
                       WHERE t.table_id = %s AND t.release_year = %s AND t.window_years = 1 AND f.position IS NOT NULL ORDER BY f.position""", (table, year)).fetchall()
                band = age = ""
                for position, label in fields:
                    if "poverty threshold" in label:
                        band = next(name for start, name in BANDS.items() if label.startswith(start))
                    elif label.endswith(":"):
                        age = label
                    elif age.endswith("to 64 years:"):
                        has = "no" if label.startswith("No ") else "yes"
                        for geo_id, value in db.execute("SELECT geo_id, estimate FROM fact.acs_area_numbers(%s, %s, '040', 1)", (f"{table}_{position:03d}", year)):
                            if geo_id[-2:] in states:
                                rows.append((kind, band, has, geo_id[-2:], year, "" if value is None or value < 0 else int(value)))
    with DATA.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["insurance", "band", "has_it", "state_fips", "year", "people"])
        writer.writerows(sorted(rows))


def load() -> tuple[dict, dict]:
    """Percent with each kind of insurance, and people, by (kind, band); 'under 138' and '138-399' are added up from their parts."""
    parts: dict = defaultdict(dict)
    with DATA.open(encoding="utf-8") as file:
        for r in csv.DictReader(file):
            if r["people"]:
                parts[r["insurance"], r["band"], r["has_it"]][r["state_fips"], int(r["year"])] = int(r["people"])
    for kind in TABLES.values():
        for has in ("yes", "no"):
            for whole, pieces in (("under 138", ("under 100", "100-137")), ("138-399", ("138-199", "200-399"))):
                for key in parts[kind, pieces[0], has]:
                    parts[kind, whole, has][key] = sum(parts[kind, piece, has][key] for piece in pieces)
    share: dict = {}
    people: dict = {}
    for kind, band, has in list(parts):
        if has == "yes":
            yes, no = parts[kind, band, "yes"], parts[kind, band, "no"]
            people[kind, band] = {k: yes[k] + no[k] for k in yes if k in no}
            share[kind, band] = {k: 100 * yes[k] / n for k, n in people[kind, band].items() if n}
    return share, people


def draw(rows: list[kit.Difference], bands: tuple[str, ...], name: str, title: str) -> None:
    """Private and public insurance side by side, by income band. ``rows`` holds a private and a public row for each band."""
    note = "Percent of adults of 19 to 64, 26 states that expanded in 2014 minus ten that did not. Lines: 95% range. Source: American Community Survey."
    drawing, axis = kit.figure(title, note, ylabel="Difference in the change, points")
    axis.axhline(0, color=kit.GREY, linewidth=1)
    for offset, kind, colour in ((-0.12, "private", kit.ORANGE), (0.12, "public", kit.BLUE)):
        own = [r for r in rows if r.name.startswith(kind)]
        places = np.arange(len(own)) + offset
        axis.vlines(places, [r.low for r in own], [r.high for r in own], color=colour, linewidth=2, alpha=0.45)
        axis.plot(places, [r.points for r in own], "o", color=colour, markersize=6, label=f"{kind.capitalize()} insurance")
    axis.set_xticks(range(len(bands)), [f"{band}%" if band[0] != "u" else band.capitalize() + "%" for band in bands])
    axis.set_xlabel("Income as percent of the poverty line")
    axis.legend(frameon=False, loc="lower right")
    kit.save(drawing, HERE / name)


def main() -> None:
    expanded, never = groups()
    if not DATA.exists():
        fetch({*expanded, *never})
    share, people = load()
    for band in ("under 138", "138-399"):  # the three tables must describe the same people
        for key, number in people["insured", band].items():
            if max(abs(people[kind, band][key] - number) for kind in ("private", "public")) > 3:
                raise kit.StudyError(f"the tables count different people for {band} in {key}")
    everyone = {k: sum(people["insured", b][k] for b in ("under 138", "138-399", "400 and over")) for k in people["insured", "under 138"]}
    share["mix", "under 138"] = {k: 100 * n / everyone[k] for k, n in people["insured", "under 138"].items()}
    rows: list[kit.Difference] = []

    def differ(kind: str, band: str, after: list[int], before: list[int], treated=expanded, control=never, note: str = "") -> kit.Difference:
        span = f"{'-'.join(str(y) for y in sorted({before[0], before[-1]}))} to {'-'.join(str(y) for y in sorted({after[0], after[-1]}))}"
        row = kit.compare(share[kind, band], treated, control, after=after, before=before, name=f"{kind}, {band}, {span}{note}")
        rows.append(row)
        return row

    no_wisconsin = [s for s in never if s != WISCONSIN]
    for year in (2021, 2022, 2023, 2024):
        for band in ("under 100", "100-137"):
            for kind in TABLES.values():
                differ(kind, band, [year], [2019])
    for band in ("under 138", "138-199", "200-399", "400 and over"):
        for kind in TABLES.values():
            differ(kind, band, [2024], [2019])
    for band in ("under 100", "100-137", "under 138"):
        for kind in TABLES.values():
            differ(kind, band, [2024], [2022])
    for year in (2017, 2018):
        for band in ("under 100", "100-137"):
            for kind in TABLES.values():
                differ(kind, band, [year], [2019], note=", before")
    differ("mix", "under 138", [2024], [2019])
    for band in ("under 100", "100-137"):
        differ("private", band, [2024], [2019], control=no_wisconsin, note=", without Wisconsin")
    later = [2015, 2016, 2017, 2018, 2019]
    others = [s for s in expanded if s not in EARLY_COVER]
    for band in ("under 138", "138-199", "200-399", "138-399", "400 and over"):
        for kind in TABLES.values():
            differ(kind, band, later, [2013])
    for kind in TABLES.values():
        differ(kind, "138-199", later, [2013], treated=others, note=", without ten states with earlier cover")
        differ(kind, "138-199", later, [2013], control=no_wisconsin, note=", without Wisconsin")
    kit.write_results(HERE / "results.csv", rows)
    for row in rows:
        print(f"{row.name:72} {row.points:6.2f}  {row.low:6.2f} to {row.high:5.2f}")
    print("left out one, private 100-137:", kit.leave_one_out(share["private", "100-137"], expanded, never, after=[2024], before=[2019]))
    print("left out one, public 138-199:", kit.leave_one_out(share["public", "138-199"], expanded, never, after=later, before=[2013]))
    with (HERE / "averages.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["insurance", "band", "year", "expansion_states", "other_states"])
        for (kind, band), values in sorted(share.items()):
            for year in SURVEYS:
                pair = [[values.get((s, year)) for s in group] for group in (expanded, never)]
                if all(v is not None for group in pair for v in group):
                    writer.writerow([kind, band, year, *(f"{np.mean(group):.1f}" for group in pair)])
    found = {r.name: r for r in rows}
    draw([found[f"{kind}, {band}, 2019 to 2024"] for kind in ("private", "public") for band in DRAWN], DRAWN, "2019_to_2024.png", "2019 to 2024: the other states caught up through private insurance")
    draw([found[f"{kind}, {band}, 2013 to 2015-2019"] for kind in ("private", "public") for band in WIDE], WIDE, "2013_to_2019.png", "2013 to 2015-2019: Medicaid reached past its income limit")


if __name__ == "__main__":
    main()
