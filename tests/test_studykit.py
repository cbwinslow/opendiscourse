"""The study toolkit finds an effect that is known, and refuses data that cannot carry a comparison."""

from __future__ import annotations

from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

from opendiscourse_research import studykit as kit

WITH, WITHOUT = [f"w{n}" for n in range(12)], [f"o{n}" for n in range(12)]


def _made(effect: float, *, seed: int = 0, noise: float = 1.0) -> dict[tuple[str, int], float]:
    """Places that all fall by one point a year, and by ``effect`` more from 2014 on in the first group."""
    random = np.random.default_rng(seed)
    return {
        (place, year): 40 + 3 * (place in WITHOUT) - (year - 2010) + (effect if place in WITH and year >= 2014 else 0) + noise * random.normal()
        for place in WITH + WITHOUT
        for year in range(2010, 2018)
    }


def test_a_known_effect_is_found_and_not_the_common_fall() -> None:
    exact = kit.compare(_made(-5, noise=0), WITH, WITHOUT, after=[2015, 2016], before=[2013])
    assert (round(exact.points, 6), round(exact.low, 6), round(exact.high, 6), exact.treated) == (-5, -5, -5, 12)
    early = kit.before_start(_made(-5, noise=0), WITH, WITHOUT, years=[2011, 2012], base=2013)
    assert [round(r.points, 6) for r in early] == [0, 0] and early[0].name == "Before the start: 2011 against 2013"


def test_the_range_holds_the_truth_about_as_often_as_it_says() -> None:
    held = 0
    for seed in range(200):
        result = kit.compare(_made(-5, seed=seed), WITH, WITHOUT, after=[2015], before=[2013], draws=400)
        held += result.low <= -5 <= result.high
    assert 170 <= held <= 200, "a range of 95% with 12 places a side is somewhat too narrow, but not far off"


def test_the_range_stays_honest_when_every_place_starts_in_its_own_year() -> None:
    held = 0
    for seed in range(150):
        random = np.random.default_rng(seed)
        values = {(p, y): random.normal() for p in WITH + WITHOUT for y in range(2010, 2026)}
        row = kit.by_years_since(values, {2012 + n: [p] for n, p in enumerate(WITH)}, WITHOUT, span=[1], years=(2010, 2025), draws=300)[0]
        held += row.low <= 0 <= row.high
    assert held >= 128, "drawn within each start year it was about one in six"


def test_the_same_data_give_the_same_range() -> None:
    values = _made(-5)
    assert kit.compare(values, WITH, WITHOUT, after=[2015], before=[2013]) == kit.compare(values, WITH, WITHOUT, after=[2015], before=[2013])


def test_a_weight_changes_who_counts() -> None:
    values = _made(-5, noise=0) | {("w0", 2015): 100.0}
    light = {p: 1.0 for p in WITH + WITHOUT} | {"w0": 1e-9}
    assert kit.compare(values, WITH, WITHOUT, after=[2015], before=[2013], weights=light).points == pytest.approx(-5, abs=1e-6)
    assert kit.compare(values, WITH, WITHOUT, after=[2015], before=[2013]).points > 0
    with pytest.raises(kit.StudyError, match="no usable weight .* for w0"):
        kit.compare(values, WITH, WITHOUT, after=[2015], before=[2013], weights=light | {"w0": 0})
    with pytest.raises(kit.StudyError, match="no usable weight .* for w0"):
        kit.compare(values, WITH, WITHOUT, after=[2015], before=[2013], weights=light | {"w0": float("inf")})


def test_no_years_is_refused() -> None:
    for after, before in (([], [2013]), ([2015], [])):
        with pytest.raises(kit.StudyError, match="no years to compare"):
            kit.compare(_made(-5), WITH, WITHOUT, after=after, before=before)


def test_one_odd_place_shows_when_it_is_left_out() -> None:
    values = _made(-5, noise=0) | {("w0", 2015): 100.0}
    low, high = kit.leave_one_out(values, WITH, WITHOUT, after=[2015], before=[2013])
    assert low == pytest.approx(-5) and high > 0


def test_groups_that_start_in_different_years_are_lined_up_by_their_start() -> None:
    first, second = WITH[:6], WITH[6:]
    values = {(p, y): 50.0 - (4 if (p in first and y >= 2013) or (p in second and y >= 2015) else 0) for p in WITH + WITHOUT for y in range(2010, 2018)}
    rows = kit.by_years_since(values, {2013: first, 2015: second}, WITHOUT, span=[-2, -1, 0, 4], years=(2010, 2017))
    assert [(r.points, r.treated) for r in rows] == [(0, 12), (0, 0), (-4, 12), (-4, 6)]
    with pytest.raises(kit.StudyError, match="only 0 places have data"):
        kit.by_years_since(values, {2013: first}, WITHOUT, span=[9], years=(2010, 2017))
    with pytest.raises(kit.StudyError, match="only 3 places have data .4 years"):
        kit.by_years_since(values, {2013: first[:3], 2015: second}, WITHOUT, span=[4], years=(2010, 2017))


@pytest.mark.parametrize(
    ("change", "treated", "control", "says"),
    [
        ({("w3", 2015): None}, WITH, WITHOUT, "1 values are missing, the first for w3 in 2015"),
        ({("w3", 2015): float("nan")}, WITH, WITHOUT, "1 values are missing"),
        ({}, WITH, [*WITHOUT[:-1], "w0"], "in both groups"),
        ({}, WITH[:4], WITHOUT, "only 4 places"),
        ({}, [*WITH, "w0"], WITHOUT, "listed twice"),
    ],
)
def test_data_that_cannot_carry_the_comparison_stop_the_study(change: dict, treated: list, control: list, says: str) -> None:
    with pytest.raises(kit.StudyError, match=says):
        kit.compare(_made(-5) | change, treated, control, after=[2015], before=[2013])


def test_the_table_and_the_figure_are_written(tmp_path: Path) -> None:
    rows = kit.before_start(_made(-5), WITH, WITHOUT, years=[2011, 2012], base=2013)
    kit.write_results(tmp_path / "results.csv", rows)
    lines = (tmp_path / "results.csv").read_text().splitlines()
    assert lines[0] == "comparison,difference,low_95,high_95,places_with,places_without" and len(lines) == 3 and lines[1].endswith(",12,12")
    pytest.importorskip("matplotlib")
    drawing, axis = kit.figure("A title", "Source: made up.", ylabel="Points")
    kit.draw_differences(axis, [2011, 2012], rows)
    kit.save(drawing, tmp_path / "figure.png")
    assert (tmp_path / "figure.png").stat().st_size > 5000


@pytest.mark.db
def test_a_study_cannot_write_to_the_database() -> None:
    import psycopg
    from db_cluster import cloned_database

    with cloned_database(), kit.read_only() as conn:
        assert conn.execute("SELECT count(*) FROM core.bill").fetchone() == (0,)
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            conn.execute("DELETE FROM core.bill")
