"""The cap on state and local tax deductions: the study behind ../2026-12-31-state-tax-deduction-cap.md.

Reads the database (read-only) and one file of the Internal Revenue Service; writes the CSV files and figures beside itself.

    uv run --no-project --with "psycopg[binary]" --with numpy --with matplotlib python docs/research/state-tax-deduction-cap/study.py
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
BEFORE = "https://www.irs.gov/pub/irs-soi/17incd.csv"
BEFORE_SHA256 = "9c6d3d02911793b8d8883a94d41d2a29aa80a856484573c45dc9f291fa7723b3"
DSN = os.environ.get("OPENDISCOURSE_DATABASE_URL", "postgresql:///opendiscourse?port=5434")
FIELDS = ("N1", "A00100", "N04470", "N18300", "A18300", "A10300")
RETURNS, INCOME, ITEMIZED, _, DEDUCTED, TAX = range(6)
PENNSYLVANIA = "42"
CLASSES = ["Under $1", "$1 under $10,000", "$10,000 under $25,000", "$25,000 under $50,000", "$50,000 under $75,000", "$75,000 under $100,000", "$100,000 under $200,000", "$200,000 under $500,000", "$500,000 or more"]
BLUE, ORANGE, GREY = "#2a6fbb", "#c8611a", "#6b7280"

VOTES = """
select v.position, v.party_at_vote, m.metadata->>'state', lpad(m.metadata->>'district', 2, '0'), v.person_id::text
from core.roll_call r
join fact.member_vote v using (roll_call_id)
left join core.membership m on m.person_id = v.person_id and m.role = 'representative'
  and m.start_date <= date '2017-12-20' and m.end_date >= date '2017-12-20'
where r.chamber = 'house' and r.roll_year = 2017 and r.roll_number = 699
"""


def before() -> tuple[dict, dict]:
    """Tax year 2017: {(state, district): 9 classes by fields}, and each state's FIPS code."""
    request = urllib.request.Request(BEFORE, headers={"User-Agent": "Mozilla/5.0 (compatible; research-script)"})
    with urllib.request.urlopen(request, timeout=90) as answer:
        content = answer.read()
    if hashlib.sha256(content).hexdigest() != BEFORE_SHA256:
        raise SystemExit(f"{BEFORE} is not the file this study used: read what changed before trusting new results")
    rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    table: dict = defaultdict(lambda: np.zeros((9, len(FIELDS))))
    codes, totals = {}, {}
    for row in rows:
        state = row["STATEFIPS"].strip().zfill(2)
        codes[row["STATE"].strip()] = state
        figures = [float(row[f].replace(",", "")) for f in FIELDS]
        place = state, row["CONG_DISTRICT"].strip().zfill(2)
        if row["agi_stub"].strip() == "Total":
            totals[place] = figures
        else:
            table[place][CLASSES.index(row["agi_stub"].strip())] = figures
    for place, figures in table.items():
        if np.abs(figures.sum(0) / np.array(totals[place]) - 1).max() > 0.005:
            raise SystemExit(f"the income classes of {place} do not add up to its total")
    return districts_only(table, "2017"), codes


def districts_only(table: dict, year: str) -> dict:
    """Leave out the state rows, after checking that a state's districts add up to them."""
    many = {s for s, d in table if d != "00"}
    for state in many:
        total = sum(v for (s, d), v in table.items() if s == state and d != "00")
        gap = np.abs(total.sum(0) / table[state, "00"].sum(0) - 1).max()
        if gap > 0.005:
            raise SystemExit(f"{year}: districts of state {state} differ from the state row by {gap:.2%}")
    return {(s, d): v for (s, d), v in table.items() if s != "00" and (d != "00" or s not in many)}


def rate(table: dict, places: list, weights: dict | None = None) -> np.ndarray:
    """Tax as a percent of income; with ``weights``, the rate of each class at that district's fixed mix of incomes."""
    out = []
    for place in places:
        tax, income = table[place][:, TAX], table[place][:, INCOME]
        if weights is None:
            out.append(100 * tax.sum() / income.sum())
        else:
            use = (income > 0) & (weights[place][:, INCOME] > 0)
            share = weights[place][use, INCOME] / weights[place][use, INCOME].sum()
            out.append(100 * float((tax[use] / income[use] * share).sum()))
    return np.array(out)


def by_states(values: np.ndarray, groups: np.ndarray, states: np.ndarray, draws: int = 5000) -> list[tuple[float, float, float]]:
    """Mean of each fifth, with the middle 95% of draws of whole states."""
    names = np.unique(states)
    sums = np.array([[values[(states == s) & (groups == g)].sum() for g in range(5)] for s in names])
    counts = np.array([[((states == s) & (groups == g)).sum() for g in range(5)] for s in names])
    generator = np.random.default_rng(20171222)
    picks = generator.integers(0, len(names), (draws, len(names)))
    with np.errstate(invalid="ignore"):
        drawn = sums[picks].sum(1) / counts[picks].sum(1)
    low, high = np.nanpercentile(drawn, [2.5, 97.5], axis=0)
    return [(float(values[groups == g].mean()), float(low[g]), float(high[g])) for g in range(5)]


def shuffled(use: np.ndarray, voted_no: np.ndarray, states: np.ndarray | None, draws: int = 20000) -> tuple[float, float]:
    """Difference in average use between no and yes votes, and how often shuffled votes give one as large."""
    generator = np.random.default_rng(20171220)
    if states is None:
        observed = use[voted_no].mean() - use[~voted_no].mean()
        order = np.argsort(generator.random((draws, len(use))), axis=1)[:, : voted_no.sum()]
        inside = use[order].mean(1)
        drawn = inside - (use.sum() - inside * voted_no.sum()) / (~voted_no).sum()
        return float(observed), float((1 + (np.abs(drawn) >= abs(observed) - 1e-9).sum()) / (draws + 1))
    # Within a state: compare each member with the average of the state's own Republicans.
    centred = use - np.array([use[states == s].mean() for s in states])
    observed = centred[voted_no].mean()
    total = np.zeros(draws)
    for state in np.unique(states[voted_no]):
        here = centred[states == state]
        number = int(voted_no[states == state].sum())
        order = np.argsort(generator.random((draws, len(here))), axis=1)[:, :number]
        total += here[order].sum(1)
    drawn = total / voted_no.sum()
    return float(observed), float((1 + (np.abs(drawn) >= abs(observed) - 1e-9).sum()) / (draws + 1))


def write(name: str, header: list[str], rows: list) -> None:
    with open(HERE / name, "w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(header)
        writer.writerows([[f"{v:.3f}" if isinstance(v, float) else v for v in row] for row in rows])
    print((HERE / name).read_text() if len(rows) < 60 else f"{name}: {len(rows)} rows")


def main() -> None:
    old, codes = before()
    with psycopg.connect(DSN, autocommit=True, options="-c default_transaction_read_only=on -c statement_timeout=100000") as connection:
        table: dict = defaultdict(lambda: np.zeros((9, len(FIELDS))))
        query = "select state_fips, district_code, agi_stub, variable, value from fact.irs_soi_district_value where tax_year = 2018 and variable = any(%s) and agi_stub > 0"
        for state, district, stub, variable, value in connection.execute(query, (list(FIELDS),)):
            table[state, district][stub - 1, FIELDS.index(variable)] = value
        votes = connection.execute(VOTES).fetchall()
    new = districts_only(table, "2018")
    if len(old) != 436 or len(new) != 436:
        raise SystemExit(f"expected 435 districts and the District of Columbia, found {len(old)} and {len(new)}")

    places = sorted(p for p in old if p[0] != PENNSYLVANIA)
    if any(p not in new for p in places):
        raise SystemExit("a district of 2017 is missing in 2018")
    states = np.array([s for s, _ in places])
    use = {p: 1000 * v[:, DEDUCTED].sum() / v[:, RETURNS].sum() for p, v in old.items()}
    measure = np.array([use[p] for p in places])
    groups = np.argsort(np.argsort(measure)) * 5 // len(places)

    def per_return(source: dict, field: int, factor: float) -> np.ndarray:
        return np.array([factor * source[p][:, field].sum() / source[p][:, RETURNS].sum() for p in places])

    old_rate, new_rate = rate(old, places), rate(new, places)
    fixed = rate(new, places, old) - rate(old, places, old)
    change, change_fixed = by_states(new_rate - old_rate, groups, states), by_states(fixed, groups, states)
    rows = []
    for g in range(5):
        inside = groups == g
        rows.append([g + 1, int(inside.sum()), float(measure[inside].min()), float(measure[inside].max()),
                     *(float(per_return(source, field, factor)[inside].mean()) for field, factor in ((DEDUCTED, 1000), (ITEMIZED, 100)) for source in (old, new)),
                     float(old_rate[inside].mean()), float(new_rate[inside].mean()), *change[g], *change_fixed[g], int(((new_rate - old_rate)[inside] > 0).sum())])
    write("groups.csv", ["fifth", "districts", "use_from", "use_to", "deducted_per_return_2017", "deducted_per_return_2018", "itemizing_pct_2017", "itemizing_pct_2018",
                         "tax_rate_2017", "tax_rate_2018", "change", "change_low", "change_high", "change_fixed_mix", "fixed_low", "fixed_high", "districts_with_higher_rate"], rows)

    classes = []
    for c, label in enumerate(CLASSES):
        if c == 0:
            continue  # no positive income to divide by
        cells = []
        for inside in (groups == 0, groups == 4):
            chosen = [p for p, i in zip(places, inside, strict=True) if i]
            a, b = (100 * sum(t[p][c, TAX] for p in chosen) / sum(t[p][c, INCOME] for p in chosen) for t in (old, new))
            cells += [float(a), float(b), float(b - a)]
        classes.append([label, *cells])
    write("classes.csv", ["income_class", "lowest_2017", "lowest_2018", "lowest_change", "highest_2017", "highest_2018", "highest_change"], classes)

    write("districts.csv", ["state_fips", "district", "use_2017", "fifth", "tax_rate_2017", "tax_rate_2018"],
          [[*p, float(m), int(g) + 1, float(a), float(b)] for p, m, g, a, b in zip(places, measure, groups, old_rate, new_rate, strict=True)])

    if any(state is None for _, _, state, _, _ in votes) or len({v[4] for v in votes}) != len(votes):
        raise SystemExit("a voter has no district, or two")
    cast = [(position, use[codes[state], district], state, district) for position, party, state, district, _ in votes if party == "R" and position in ("yes", "no")]
    no = np.array([position == "no" for position, *_ in cast])
    values, where = np.array([u for _, u, _, _ in cast]), np.array([s for _, _, s, _ in cast])
    results = [["Republicans voting yes / no", f"{(~no).sum()} / {no.sum()}", "", ""],
               ["Average use, yes / no", f"{values[~no].mean():.0f} / {values[no].mean():.0f}", "", ""]]
    for label, within in (("Difference, all Republicans", None), ("No voters above the average of their own state's Republicans", where)):
        observed, chance = shuffled(values, no, within)
        results.append([label, f"{observed:.0f}", f"{chance:.5f}", ""])
    order = np.argsort(np.argsort(values)) * 5 // len(values)
    for g in range(5):
        results.append([f"Republican fifth {g + 1}: no votes of votes", f"{no[order == g].sum()} of {(order == g).sum()}", "", f"{values[order == g].min():.0f}-{values[order == g].max():.0f}"])
    results.append(["Highest fifth of all districts in 2017", "", "", ""])
    edge = np.sort(np.array(list(use.values())))[int(len(use) * 0.8)]
    results.append(["Districts at or above that edge: party of the member voting", "; ".join(f"{party} {position} {n}" for (party, position), n in sorted(
        {(p, q): sum(1 for q2, p2, s, d, _ in votes if (p2, q2) == (p, q) and use[codes[s], d] >= edge) for q, p, *_ in votes}.items())), "", f"{edge:.0f}"])
    results += [[f"No: {s}-{d}", f"{u:.0f}", "", ""] for position, u, s, d in sorted(cast, key=lambda x: -x[1]) if position == "no"]
    write("votes.csv", ["what", "value", "chance_of_as_large", "note"], results)

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})

    def style(axis) -> None:
        axis.spines[["top", "right"]].set_visible(False)
        axis.grid(axis="y", color="#e5e7eb", linewidth=0.8)
        axis.set_axisbelow(True)

    figure, axis = plt.subplots(figsize=(8, 4.8), dpi=150)
    axis.axhline(0, color=GREY, linewidth=1)
    axis.scatter(measure / 1000, new_rate - old_rate, s=14, color=BLUE, alpha=0.55, linewidth=0)
    axis.set_xlabel("Taxes deducted per return in 2017, thousand dollars")
    axis.set_ylabel("Change in tax rate, percentage points")
    axis.set_title("Federal tax liability as a share of income, 2017 to 2018", loc="left", weight="bold")
    style(axis)
    figure.text(0.01, 0.01, "One dot is one congressional district; Pennsylvania left out (new lines in 2018). Source: IRS Statistics of Income.", fontsize=7.5, color=GREY)
    figure.tight_layout(rect=(0, 0.03, 1, 1))
    figure.savefig(HERE / "tax_rate_change.png")

    figure, axis = plt.subplots(figsize=(8, 3.6), dpi=150)
    jitter = np.random.default_rng(1).uniform(-0.28, 0.28, len(values))
    for flag, colour, height in ((False, BLUE, 0), (True, ORANGE, 1)):
        axis.scatter(values[no == flag] / 1000, height + jitter[no == flag], s=20, color=colour, alpha=0.65, linewidth=0)
    axis.set_yticks([0, 1], [f"Voted yes ({(~no).sum()})", f"Voted no ({no.sum()})"])
    axis.set_xlabel("Taxes deducted per return in the member's district in 2017, thousand dollars")
    axis.set_title("House Republicans on final passage, 20 December 2017", loc="left", weight="bold")
    style(axis)
    axis.grid(axis="y", visible=False)
    figure.text(0.01, 0.01, "One dot is one member; the height within a row has no meaning. Source: House Clerk roll call 699; IRS Statistics of Income.", fontsize=7.5, color=GREY)
    figure.tight_layout(rect=(0, 0.04, 1, 1))
    figure.savefig(HERE / "votes.png")


if __name__ == "__main__":
    main()
