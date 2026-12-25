"""Finding a Census figure and a place, following one over the years and comparing many, through the command, the API and the AI tools."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_acs_areas import FILES, SHELLS, _load, _package, database  # noqa: F401
from typer.testing import CliRunner

from opendiscourse_research.cli import app
from opendiscourse_research.web import api, census, mcp_server, queries

NATION, STATE, BLOCKS = "0100000US", "0400000US01", "1500000US010010201001"


def test_ids_are_told_from_words() -> None:
    assert census.is_figure_id("b19013_001") and census.is_figure_id("B07404EPR_001") and census.is_table_id("C16001")
    assert not census.is_figure_id("B19013") and not census.is_table_id("median rent")
    assert (census.level_code("County"), census.level_code("795")) == ("050", "795")
    with pytest.raises(ValueError, match="three-digit"):
        census.level_code("village")


@pytest.mark.parametrize(("value", "margin", "expected"), [
    (10.0, 2.0, (10.0, 2.0, None)), (None, None, (None, None, "could not be calculated")), (-5.0, 1.0, (-5.0, 1.0, None)),
    (-666666666.0, -222222222.0, (None, None, "too few people were asked to calculate a figure")),
    (250001.0, -333333333.0, (250001.0, None, "the median lies in the lowest or highest bracket, so it has no margin of error")),
])
def test_a_marker_never_becomes_a_number(value: float | None, margin: float | None, expected: tuple[object, ...]) -> None:
    assert tuple(census._reading(value, margin).values()) == expected


@pytest.fixture
def three_releases(database: bool, tmp_path: Path) -> None:  # noqa: F811
    """2022 over five years and of one year, and a 2021 release whose table B01001 has its two lines the other way round and lacks B98013."""
    _package(tmp_path / "five")
    _load()
    _package(tmp_path / "one", {**FILES, "b01001": FILES["b01001"].replace("331097593", "333287557")}, window=1)
    _load(window=1)
    turned = SHELLS.replace("B01001_001|Total:", "B01001_001|Male:").replace("B01001|2.0|1|B01001_002|Male:", "B01001|2.0|0|B01001_002|Total:")
    _package(tmp_path / "old", {name: text for name, text in FILES.items() if name != "b98013"}, turned.split("B98013|1.0")[0], year=2021)
    _load(2021)


@pytest.mark.db
def test_figures_and_places_are_found(three_releases: None) -> None:
    with queries.connect_readonly() as conn:
        def figures(q: str, limit: int = 25) -> list[tuple[str, str]]:
            return [(one["id"], one["label"]) for one in census.find_figures(conn, q, limit=limit)["figures"]]

        assert figures("male sex") == [("B01001_002", "Total, Male")] and figures("sex by age") == [("B01001_001", "Total")]
        assert figures("b01001") == [("B01001_001", "Total"), ("B01001_002", "Total, Male")] and figures("B01001_002") == [("B01001_002", "Total, Male")]
        assert figures("median income") == [("B19013_001", "Median income")] and figures("%") == figures("nowhere") == []
        found = census.find_figures(conn, "b01001", limit=1)
        assert found["more"] and found["figures"][0]["releases"] == {"five_year": [2021, 2022], "one_year": [2022]}
        assert not census.find_figures(conn, "b01001")["more"]

        def places(q: str, level: str | None = None) -> list[tuple[str, str]]:
            return [(one["geo_id"], one["kind"]) for one in census.find_places(conn, q, level=level)["places"]]

        assert places("alabama") == places("01") == places(STATE) == [(STATE, "state")]
        assert places("group block") == [(BLOCKS, "block-group")] and places("alabama", "county") == places("nowhere") == []
        assert places("a") == [(NATION, "nation"), (STATE, "state")]


@pytest.mark.db
def test_a_place_that_is_gone_from_the_newest_release_is_still_found(three_releases: None) -> None:
    from opendiscourse_research.db import connect

    with connect() as conn:
        conn.execute("UPDATE fact.acs_area SET geo_id = '0400000US99', name = 'Franklin' WHERE geo_id = %s AND release_year = 2021", (STATE,))
    with queries.connect_readonly() as conn:
        assert census.find_places(conn, "franklin")["places"] == [{"geo_id": "0400000US99", "name": "Franklin", "kind": "state", "newest_release": 2021}]
        history = census.get_place_history(conn, "B01001_002", "0400000US99")
    assert history is not None and [(row["year"], row["note"]) for row in history["five_year"]] == [(2021, None), (2022, "this place is not in the release")]


@pytest.mark.db
def test_one_place_over_the_years(three_releases: None) -> None:
    with queries.connect_readonly() as conn:
        nation = census.get_place_history(conn, "b01001_001", NATION)
        assert nation is not None
        assert [(row["year"], row["estimate"], row["margin"], row["other_label"]) for row in nation["five_year"]] == [
            (2021, 331097593, None, "Male"), (2022, 331097593, None, None)], "a line that meant something else that year is pointed out"
        assert [(row["year"], row["estimate"]) for row in nation["one_year"]] == [(2022, 333287557)] and nation["note"] is None
        assert nation["five_year"][0]["note"] == "set equal to an official count, so it has no margin of error" and len(nation["files"]) == 3

        def notes(figure: str, place: str) -> list[str | None]:
            found = census.get_place_history(conn, figure, place)
            assert found is not None
            assert all(row["estimate"] is None for row in found["five_year"] if row["note"])
            return [row["note"] for row in found["five_year"]]

        assert notes("B19013_001", STATE) == ["not published for this place"] * 2
        assert notes("B19013_001", BLOCKS) == ["too few people were asked to calculate a figure"] * 2
        assert notes("B01001_002", BLOCKS) == ["could not be calculated"] * 2
        assert notes("B98013_001", NATION) == ["we hold no such figure for this release", None]
        assert census.get_place_history(conn, "B19013_009", NATION) is None is census.get_place_history(conn, "B19013_001", "0400000US77")
        for figure, place in (("income", NATION), ("B19013", NATION), ("B19013_001", "Alabama")):
            with pytest.raises(ValueError):
                census.get_place_history(conn, figure, place)


@pytest.mark.db
def test_the_command_the_api_and_the_tools_agree(three_releases: None) -> None:
    client, run = TestClient(api.create_app()), CliRunner()
    asked = {
        "/api/census/figures?q=income": ("find_census_figures", {"q": "income"}),
        "/api/census/places?q=alabama&level=state": ("find_census_places", {"q": "alabama", "level": "state"}),
        f"/api/census/B01001_001/place/{NATION}": ("get_census_place_history", {"figure": "B01001_001", "geo_id": NATION}),
        "/api/census/B01001_001/level/state?state=01": ("get_census_figure_by_place", {"figure": "B01001_001", "level": "state", "state": "01"}),
    }
    for path, (tool, arguments) in asked.items():
        assert client.get(path).json() == mcp_server.call_tool(tool, arguments), path
    states = client.get("/api/census/B01001_001/level/state").json()
    assert (states["year"], states["years_covered"], states["kind"], states["places"][0]["estimate"]) == (2022, 5, "state", 5028092)
    small = client.get("/api/census/B19013_001/level/block-group").json()
    assert (small["places"], small["places_with_a_figure"], small["places_without_a_figure"]) == ([], 0, 1)
    for path, status in {f"/api/census/B19013_009/place/{NATION}": 404, "/api/census/B01001_001/level/state?year=1999": 404, "/api/census/B01001_001/level/village": 400,
                         "/api/census/B01001_001/level/nation?state=01": 400, "/api/census/B01001_001/level/state?window=3": 400, "/api/census/x/place/y": 400}.items():
        assert client.get(path).status_code == status, path
    for tool, arguments in (("get_census_place_history", {"figure": "B19013_009", "geo_id": NATION}), ("get_census_figure_by_place", {"figure": "B19013_009", "level": "state"})):
        with pytest.raises(ValueError, match="No "):
            mcp_server.call_tool(tool, arguments)

    def shown(*args: str, code: int = 0) -> str:
        result = run.invoke(app, ["census", *args])
        assert result.exit_code == code, result.output
        return result.output

    assert "B19013_001  Median income  [Median Income; 1 lines]" in shown("income")
    history = shown("B01001_001", "--place", "alabama")
    assert "5-year average to 2022     5,028,092" in history and "single year 2022" in history and "[line then: Male]" in history
    assert shown("B01001_001", "--place", STATE, "--csv").startswith("years_covered,year,estimate,margin,note,other_label\n5,2021,5028092.0,,")
    assert "5,028,092  Alabama  0400000US01\n1 places have a figure, 0 have none." in shown("B01001_001", "--level", "state")
    assert "several places match" in shown("B01001_001", "--place", "a", code=2) and "no place" in shown("B01001_001", "--place", "nowhere", code=2)
    assert "need a figure id" in shown("income", "--level", "state", code=2)
