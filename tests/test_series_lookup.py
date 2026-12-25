"""Finding a national series by its words and reading its values, through the command, the API and the AI tools."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_federal_reserve import edition, small  # noqa: F401
from test_national_accounts import release
from test_national_statistics import Keep, keep, load  # noqa: F401
from typer.testing import CliRunner

from opendiscourse_research.cli import app
from opendiscourse_research.web import api, mcp_server, queries, series


@pytest.mark.parametrize(("text", "expected"), [("bea:A191RC:Q", True), (" FRB:H15:X_N.A ", True), ("gdp", False), ("bea:A191RC", False), ("bea::Q", False), ("x:y:z", False)])
def test_an_id_is_told_from_words(text: str, expected: bool) -> None:
    assert series.is_series_id(text) is expected


@pytest.fixture
def both(keep: Keep, tmp_path: Path, small: None) -> Iterator[None]:  # noqa: F811
    release(keep)
    load("national_accounts", 2026)
    edition(keep, tmp_path)
    load("federal_reserve", 2026)
    yield


@pytest.mark.db
def test_a_series_is_found_and_read(both: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(series._SPELLED_OUT, "gdp", "label a191rc")
    with queries.connect_readonly() as conn:
        def ids(q: str, **options: object) -> list[str]:
            return [row["id"] for row in series.find_series(conn, q, **options)["series"]]  # type: ignore[arg-type]

        gdp = ids("gdp")
        assert len(gdp) == 3 and all(one.startswith("bea:A191RC:") for one in gdp) and ids("a191rc") == gdp
        assert ids("leases LOANS") == ["frb:H8:S1", "frb:Z1:S1", "frb:Z1:S2"] == ids("leases", source="frb")
        assert ids("leases", source="bea") == ids("%") == ids("_") == ids("loans nowhere") == []
        assert len(ids("leases", limit=2)) == 2
        found = series.get_series(conn, "FRB:h8:s1")
        assert found is not None and found["values"] == [{"period": "2026-12-01", "amount": 1.5e9, "status": None}] and not found["more"]
        assert (found["series"]["title"], found["series"]["unit"], found["series"]["id"]) == ("Loans & leases", "Currency", "frb:H8:S1")
        assert len(found["files"]) == 1 and len(found["files"][0]["checksum_sha256"]) == 64
        assert series.get_series(conn, "frb:H8:S1", start=date(2027, 1, 1)) == {**found, "values": [], "files": []}
        for missing in ("frb:H8:S2", "bea:A191RC:X", "bea:NOPE:Q"):
            assert series.get_series(conn, missing) is None
        everything = series.get_series(conn, gdp[0])
        assert everything is not None and everything["values"]
        for wrong in (lambda: series.find_series(conn, "  "), lambda: series.find_series(conn, "x", source="fred"), lambda: series.get_series(conn, "gdp")):
            with pytest.raises(ValueError):
                wrong()


@pytest.mark.db
def test_the_command_the_api_and_the_tools_agree(both: None) -> None:
    client, run = TestClient(api.create_app()), CliRunner()
    found = client.get("/api/series/search", params={"q": "leases"}).json()
    assert found == mcp_server.call_tool("find_series", {"q": "leases"})
    one = client.get("/api/series/frb:H8:S1").json()
    assert one == mcp_server.call_tool("get_series", {"series_id": "frb:H8:S1", "start": "2026-01-01"})
    assert client.get("/api/series/frb:H8:NO").status_code == 404 and client.get("/api/series/gdp").status_code == 400
    assert client.get("/api/series/search", params={"q": "x", "source": "fred"}).status_code == 400
    with pytest.raises(ValueError, match="No series"):
        mcp_server.call_tool("get_series", {"series_id": "frb:H8:NO"})
    assert "frb:H8:S1  Loans & leases" in run.invoke(app, ["series", "leases"]).output
    assert "2026-12-01  1,500,000,000\n" in run.invoke(app, ["series", "frb:H8:S1"]).output
    assert run.invoke(app, ["series", "frb:H8:S1", "--csv"]).output == "period,amount,status\n2026-12-01,1500000000.0,\n"
    first = run.invoke(app, ["series", "bea:A191RC:Q", "--limit", "1"])
    assert first.exit_code == 0 and "Only the newest" not in first.output, "one value is all there is"
    assert "No series has all" in run.invoke(app, ["series", "nowhere"]).output
    assert run.invoke(app, ["series", "frb:H8:NO"]).exit_code == 2
