"""Medicaid expansion and the uninsured: the study behind ../2026-12-31-medicaid-expansion-and-the-uninsured.md.

Reads the database (read-only) and one file of the Centers for Medicare & Medicaid Services; writes the CSV files and figures beside itself.

    uv run --no-project --with "psycopg[binary]" --with numpy --with matplotlib python docs/research/medicaid-expansion/study.py
"""

from __future__ import annotations

import csv
import hashlib
import io
import os
import urllib.request
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import psycopg

HERE = Path(__file__).parent
ENROLLMENT = "https://download.medicaid.gov/data/medicaid-enrollment-new-adult-group-02052026.csv"
SPENDING = "https://download.medicaid.gov/data/medicaid-cms-64-new-adult-group-expenditures-dataset-02172026.csv"
SHA256 = {
    ENROLLMENT: "319b5ab1c3b3bdfb208677f772305fdb8935e975b26ee7fe64149f2d0f5c6b62",
    SPENDING: "1b9232bac8abcb92f74963962b0d31d9ea299176120d657b22eae680810377e5",
}
DSN = os.environ.get("OPENDISCOURSE_DATABASE_URL", "postgresql:///opendiscourse?port=5434")
NEVER = {"Alabama", "Florida", "Georgia", "Kansas", "Mississippi", "South Carolina", "Tennessee", "Texas", "Wisconsin", "Wyoming"}
EARLY = {"06", "09", "10", "11", "25", "27", "34", "36", "50", "53"}
WISCONSIN = "55"
YEARS = list(range(2008, 2025))
DRAWS = 2000
BLUE, ORANGE, GREY = "#2a6fbb", "#c8611a", "#6b7280"


def published(url: str) -> list[dict[str, str]]:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; research-script)"})
    with urllib.request.urlopen(request, timeout=60) as answer:
        content = answer.read()
    found = hashlib.sha256(content).hexdigest()
    if found != SHA256[url]:
        raise SystemExit(f"{url} is not the file this study used (SHA-256 {found}): read what changed before trusting new results")
    return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))


def spending() -> list[tuple[int, int, float, float]]:
    """Spending on the new adult group by federal fiscal year (October to September): quarters, all, federal share."""
    states: dict = defaultdict(lambda: [0.0, 0.0])
    nation: dict = defaultdict(float)
    quarters = defaultdict(set)

    def number(text: str) -> float:
        text = text.replace(",", "").replace("$", "").strip()
        if text in ("", "N/A", "-"):
            return 0.0
        return -float(text.strip("()")) if text.startswith("(") else float(text)

    for row in published(SPENDING):
        text = row["Quarter End Date"].strip()
        if "/" in text:
            month, _, year = (int(part) for part in text.split("/"))
        else:
            year, month = int(text[:4]), int(text[5:7])
        fiscal = (year if year > 99 else year + 2000) + (month > 9)
        total = number(row["Total Computable VIII Group Expenditures"])
        if row["State"].strip() == "National Totals":
            nation[fiscal] += total
            quarters[fiscal].add(month)
        else:
            states[fiscal][0] += total
            states[fiscal][1] += number(row["Total Federal Share VIII Group Expenditures"])
    for fiscal, total in nation.items():
        if abs(total - states[fiscal][0]) > 1e-4 * total:
            message = f"fiscal {fiscal}: states add up to {states[fiscal][0]:,.0f}, the file says {total:,.0f}"
            if len(quarters[fiscal]) == 4:
                raise SystemExit(message)
            print(message, "(not all quarters are published)")
    return [(y, len(quarters[y]), states[y][0], states[y][1]) for y in sorted(nation)]


def expansion_months() -> dict[str, set[tuple[int, int]]]:
    """Months with people in the new adult group, by state name as published."""
    months: dict[str, set[tuple[int, int]]] = defaultdict(set)
    for row in published(ENROLLMENT):
        # The file writes one number as 74423.0, "181,532 " or N/A, and one state as "Idaho", "Idaho " or "Idaho *".
        name = row["State"].replace("*", "").strip().lower()
        name = "district of columbia" if name == "dist. of col." else name
        count = row["Total VIII Group Enrollees"].replace(",", "").strip()
        if count in ("", "N/A") or float(count) <= 0:
            continue
        months[name].add((int(row["Enrollment Year"]), int(row["Enrollment Month"])))
    return months


def read(connection: psycopg.Connection) -> tuple[dict, dict, dict, dict]:
    names = dict(connection.execute("select geoid, name from core.geography where geography_type = 'state'").fetchall())
    rates: dict = defaultdict(dict)
    people: dict = defaultdict(dict)
    for income in (3, 5):
        for version in ("Updated", "Original"):
            rows = connection.execute(
                """select state_fips, year, uninsured_pct::float8, people from fact.health_insurance_estimate
                   where county_fips = '000' and (agecat, racecat, sexcat, iprcat) = (1, 0, 0, %s) and year >= 2008
                     and (year <> 2013 or trim(version) = %s)""",
                (income, version),
            ).fetchall()
            for fips, year, rate, count in rows:
                if (fips, year) in rates[income, version]:
                    raise SystemExit(f"two figures for state {fips} in {year}")
                rates[income, version][fips, year] = rate
                people[income, version][fips, year] = count
    survey = {}
    for year in [y for y in range(2012, 2025) if y != 2020]:
        fields = connection.execute(
            """select f.position, f.label from fact.acs_area_field f join fact.acs_area_table t using (table_key)
               where t.table_id = 'C27016' and t.release_year = %s and t.window_years = 1 and f.position is not null order by f.position""",
            (year,),
        ).fetchall()
        insured, uninsured, band, age = [], [], "", ""
        for position, label in fields:
            if "poverty threshold" in label:
                band = label
            elif label.endswith("over:") or "years" in label:
                age = label
            elif band.startswith(("Under 1.38", "Under 1.00", "1.00 to 1.37")) and age.endswith("to 64 years:"):
                (uninsured if label.startswith("No ") else insured).append(position)
        if len(insured) != len(uninsured) or not insured:
            raise SystemExit(f"C27016 of {year} is laid out in an unknown way")
        counts: dict = defaultdict(lambda: [0.0, 0.0])
        for group, positions in ((0, insured), (1, uninsured)):
            for position in positions:
                # This function locks 19 parts of the survey table; a join written by hand locks thousands and can stop other jobs.
                field = f"C27016_{position:03d}"
                for geo_id, value in connection.execute("select geo_id, estimate from fact.acs_area_numbers(%s, %s, '040', 1)", (field, year)):
                    if value is None or value < 0:  # the publisher writes codes such as -666666666 for a missing estimate
                        raise SystemExit(f"{field} of {year} has no estimate for {geo_id}: {value}")
                    counts[geo_id[-2:]][group] += value
        for fips, (covered, without) in counts.items():
            survey[fips, year] = 100 * without / (without + covered)
    return names, rates, people, survey


def change(rates: dict, states: list[str], after: list[int], before: list[int]) -> np.ndarray:
    return np.array([np.mean([rates[s, y] for y in after]) - np.mean([rates[s, y] for y in before]) for s in states])


def compare(rates, treated, control, after, before, weights=None, seed=1) -> tuple[float, float, float]:
    """Difference of the two groups' mean changes, with the middle 95% of resampled states."""
    a, b = change(rates, treated, after, before), change(rates, control, after, before)
    wa = np.array([weights[s, 2013] for s in treated], float) if weights else np.ones(len(a))
    wb = np.array([weights[s, 2013] for s in control], float) if weights else np.ones(len(b))
    random = np.random.default_rng(seed)
    ia, ib = random.integers(0, len(a), (DRAWS, len(a))), random.integers(0, len(b), (DRAWS, len(b)))
    drawn = (a[ia] * wa[ia]).sum(1) / wa[ia].sum(1) - (b[ib] * wb[ib]).sum(1) / wb[ib].sum(1)
    low, high = np.percentile(drawn, [2.5, 97.5])
    return float(np.average(a, weights=wa) - np.average(b, weights=wb)), float(low), float(high)


def by_years_since(rates, cohorts, control, span) -> list[tuple[int, float, float, float, int]]:
    """Each group against the comparison states from the year before it expanded, averaged over states."""
    random = np.random.default_rng(1)
    draws_control = random.integers(0, len(control), (DRAWS, len(control)))
    out = []
    for distance in span:
        if distance == -1:
            out.append((distance, 0.0, 0.0, 0.0, 0))
            continue
        own, other, other_drawn = [], [], []
        for year, states in cohorts.items():
            if not YEARS[0] <= year + distance <= YEARS[-1]:
                continue
            a = change(rates, states, [year + distance], [year - 1])
            b = change(rates, control, [year + distance], [year - 1])
            own.extend(a)
            other.extend([b.mean()] * len(a))
            other_drawn.extend([b[draws_control].mean(1)] * len(a))
        # All states are drawn together: drawn within each start year, a year with one state would never vary.
        total = len(own)
        picks = random.integers(0, total, (DRAWS, total))
        drawn = (np.array(own)[picks] - np.array(other_drawn)[picks, np.arange(DRAWS)[:, None]]).mean(1)
        low, high = np.percentile(drawn, [2.5, 97.5])
        out.append((distance, float(np.mean(own) - np.mean(other)), float(low), float(high), total))
    return out


def style(axis) -> None:
    axis.spines[["top", "right"]].set_visible(False)
    axis.grid(axis="y", color="#e5e7eb", linewidth=0.8)
    axis.set_axisbelow(True)


def main() -> None:
    months = expansion_months()
    # One transaction per read, so that locks on the many parts of the survey table do not add up.
    with psycopg.connect(DSN, autocommit=True, options="-c default_transaction_read_only=on -c statement_timeout=60000") as connection:
        names, rates, people, survey = read(connection)
    main_rates, poor = rates[3, "Updated"], people[3, "Updated"]
    states = sorted({s for s, _ in main_rates})
    if len(states) != 51 or any((s, y) not in main_rates or main_rates[s, y] is None for s in states for y in YEARS):
        raise SystemExit("a state or year is missing")
    enrolled = {s: months.get(names[s].lower(), set()) for s in states}
    first = {s: min(m, default=None) for s, m in enrolled.items()}
    # Expanded from the first calendar year with at least six months of people in the new group.
    start = {s: next((y for y in YEARS if sum(year == y for year, _ in m) >= 6), None) for s, m in enrolled.items()}
    never = [s for s in states if start[s] is None]
    cohorts = defaultdict(list)
    for s in states:
        if start[s]:
            cohorts[start[s]].append(s)
    of_2014 = cohorts[2014]
    # A state whose name is spelled differently in the file would otherwise pass for one that never expanded.
    if {names[s] for s in never} != NEVER or len(of_2014) != 26:
        raise SystemExit(f"the groups of states changed: never {sorted(names[s] for s in never)}, in 2014 {len(of_2014)}")
    print("never:", [names[s] for s in never])
    print({y: [names[s] for s in c] for y, c in sorted(cohorts.items()) if y != 2014}, len(of_2014))

    with open(HERE / "expansion_dates.csv", "w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["state_fips", "state", "first_month_with_enrollees", "first_year_counted"])
        writer.writerows([s, names[s], "" if first[s] is None else f"{first[s][0]}-{first[s][1]:02d}", start[s] or ""] for s in states)

    after = list(range(2015, 2020))
    results = []

    def add(name, *arguments, **options):
        results.append((name, *compare(*arguments, **options), len(arguments[1]), len(arguments[2])))

    add("Main result: 2013 to 2015-2019", main_rates, of_2014, never, after, [2013])
    for year in range(2008, 2013):
        add(f"Before the law: {year} against 2013", main_rates, of_2014, never, [year], [2013])
    add("Weighted by poor adults", main_rates, of_2014, never, after, [2013], weights=poor)
    add("Without ten states with earlier cover", main_rates, [s for s in of_2014 if s not in EARLY], never, after, [2013])
    add("Without Wisconsin", main_rates, of_2014, [s for s in never if s != WISCONSIN], after, [2013])
    add("Original version of 2013", rates[3, "Original"], of_2014, never, after, [2013])
    add("From the average of 2011-2013", main_rates, of_2014, never, after, [2011, 2012, 2013])
    add("Incomes 138-400% of poverty", rates[5, "Updated"], of_2014, never, after, [2013])
    add("Second source: survey table C27016", survey, of_2014, never, after, [2013])
    add("Second source, before the law: 2012 against 2013", survey, of_2014, never, [2012], [2013])
    add("Added after the results: 2013 to 2024", main_rates, of_2014, never, [2024], [2013])
    add("Added after the results: 2013 to 2024, second source", survey, of_2014, never, [2024], [2013])
    left_out = [compare(main_rates, [t for t in of_2014 if t != s], [c for c in never if c != s], after, [2013])[0] for s in of_2014 + never]
    since = by_years_since(main_rates, cohorts, never, range(-6, 11))
    later = by_years_since(main_rates, {y: c for y, c in cohorts.items() if y > 2014}, never, range(-6, 6))

    with open(HERE / "results.csv", "w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["comparison", "difference_points", "low_95", "high_95", "expansion_states", "comparison_states"])
        writer.writerows([n, *(f"{v:.2f}" for v in (d, lo, hi)), a, b] for n, d, lo, hi, a, b in results)
        writer.writerow(["Lowest and highest with one state left out", "", f"{min(left_out):.2f}", f"{max(left_out):.2f}", "", ""])
        for label, series in (("All groups", since), ("Groups after 2014", later)):
            writer.writerows([f"{label}: {k:+d} years", *(f"{v:.2f}" for v in (d, lo, hi)), n, len(never)] for k, d, lo, hi, n in series)
    with open(HERE / "spending.csv", "w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["federal_fiscal_year", "quarters_in_file", "new_adult_group_dollars", "federal_share_dollars"])
        writer.writerows([y, q, f"{a:.0f}", f"{b:.0f}"] for y, q, a, b in spending())
    for name in ("spending.csv", "results.csv"):
        print((HERE / name).read_text())
    for label, group in (("2014", of_2014), ("never", never)):
        print(label, {y: round(float(np.mean([main_rates[s, y] for s in group])), 1) for y in YEARS})
    print("survey", {y: [round(float(np.mean([survey[s, y] for s in g])), 1) for g in (of_2014, never)] for y in sorted({y for _, y in survey})})

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "svg.hashsalt": "od"})
    figure, axis = plt.subplots(figsize=(8, 4.6), dpi=150)
    for group, colour, label in ((of_2014, BLUE, f"{len(of_2014)} states that expanded in 2014"), (never, ORANGE, f"{len(never)} states without the expansion")):
        line = [np.mean([main_rates[s, y] for s in group]) for y in YEARS]
        axis.plot(YEARS, line, color=colour, linewidth=2.2, marker="o", markersize=4)
        axis.annotate(label, (2019.5, line[YEARS.index(2019)]), textcoords="offset points", xytext=(0, 12), color=colour, ha="center", weight="bold")
    axis.axvline(2013.5, color=GREY, linewidth=1, linestyle="--")
    axis.text(2013.4, 2, "Expansion begins\nJanuary 2014", color=GREY, ha="right", va="bottom", fontsize=9)
    axis.set_ylim(0, 50)
    axis.set_ylabel("Percent uninsured")
    axis.set_title("Poor adults without health insurance, 2008-2024", loc="left", weight="bold")
    style(axis)
    figure.text(0.01, 0.01, "Ages 18-64, income up to 138% of poverty; every state counts once. Source: Census, Small Area Health Insurance Estimates.", fontsize=7.5, color=GREY)
    figure.tight_layout(rect=(0, 0.03, 1, 1))
    figure.savefig(HERE / "uninsured_by_group.png")

    figure, axis = plt.subplots(figsize=(8, 4.6), dpi=150)
    x = [r[0] for r in since]
    axis.axhline(0, color=GREY, linewidth=1)
    axis.axvline(-0.5, color=GREY, linewidth=1, linestyle="--")
    axis.vlines(x, [r[2] for r in since], [r[3] for r in since], color=BLUE, linewidth=2, alpha=0.45)
    axis.plot(x, [r[1] for r in since], "o", color=BLUE, markersize=6)
    axis.set_xlabel("Years since the state expanded (0 = first year counted)")
    axis.set_ylabel("Difference, percentage points")
    axis.set_title("Uninsured poor adults: expansion states against the others", loc="left", weight="bold")
    axis.set_xticks(x)
    style(axis)
    figure.text(0.01, 0.01, "Each state against those without the expansion, from the year before it expanded. Lines: middle 95% of 2,000 draws of states.", fontsize=7.5, color=GREY)
    figure.tight_layout(rect=(0, 0.03, 1, 1))
    figure.savefig(HERE / "difference_by_year.png")


if __name__ == "__main__":
    main()
