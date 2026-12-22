"""ACS tables for every release: parsing, map choice, resume and catalog agreement."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import acs_tables
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.providers.census_acs import AcsClient, CensusApiError

HEAD = ["B19013_001E", "B19013_001EA", "B19013_001M", "B19013_001MA", "GEO_ID", "NAME"]
ROWS = {
    "us:1": [["62843", None, "121", None, "0100000US", "United States"]],
    "state:*": [["50536", None, "300", None, "0400000US01", "Alabama"]],
    "county:*": [["-666666666", "-", "-222222222", "**", "0500000US01001", "Autauga County, Alabama"]],
    "congressional district:*": [
        ["49773", None, "762", None, "5001600US0101", "Congressional District 1 (116th Congress), Alabama"],
        ["1", None, "1", None, "5001600US01ZZ", "Congressional Districts not defined (116th Congress), Alabama"],
    ],
}
FIELDS = json.dumps({"variables": {
    "B19013_001E": {"label": "Estimate!!Median household income"}, "B19013_001M": {"label": "Margin"}, "NAME": {"label": "n"},
}}).encode()


def _client(calls: list[str] | None = None) -> AcsClient:
    def answer(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(request.url.path)
        if request.url.path.endswith("/groups.json"):
            return httpx.Response(200, json={"groups": [{"name": "B19013"}]})
        if "/groups/" in request.url.path:
            return httpx.Response(200, content=FIELDS)
        return httpx.Response(200, json=[HEAD, *ROWS[request.url.params["for"]]])

    return AcsClient("secret", http=httpx.Client(transport=httpx.MockTransport(answer)), wait=0)


def test_parse_keeps_withheld_cells_empty_and_reads_the_congress() -> None:
    fields = list(acs_tables.table_fields(FIELDS, "B19013"))
    assert fields == ["B19013_E001"]
    county = acs_tables.parse_rows(json.dumps([HEAD, *ROWS["county:*"]]).encode(), "B19013", fields, "county")[0]
    assert (county["geoid"], county["estimates"], county["margins"]) == ("01001", [None], [None])
    districts = acs_tables.parse_rows(
        json.dumps([HEAD, *ROWS["congressional district:*"]]).encode(), "B19013", fields, "congressional_district")
    assert [(d["geoid"], d["congress"]) for d in districts] == [("0101", 116)]


def test_unlisted_estimate_column_is_refused() -> None:
    content = json.dumps([["B19013_002E", *HEAD], ["1", *ROWS["state:*"][0]]]).encode()
    with pytest.raises(acs_tables.AcsTableError, match="not in the field list"):
        acs_tables.parse_rows(content, "B19013", ["B19013_E001"], "state")


def test_errors_never_show_the_key() -> None:
    http = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(400, text="bad")))
    with pytest.raises(CensusApiError) as caught:
        AcsClient("secret", http=http, wait=0).rows(2019, "B19013", "state")
    assert "secret" not in str(caught.value)


def test_core_table_list_has_no_repeats() -> None:
    tables = acs_tables.core_tables()
    assert len(tables) == len(set(tables)) > 50


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
@pytest.mark.usefixtures("database")
def test_load_is_repeatable_and_readable_by_field(tmp_path: Path) -> None:
    calls: list[str] = []
    first = acs_tables.AcsTablesConnector(year=2019, tables=["B19013", "B28002"], retain_dir=tmp_path, client=_client(calls))
    run_connector(first)
    assert (first.result["parsed"], first.result["inserted"]) == (4, 4)
    assert first.result["not_published"] == ["B28002"]
    assert first.result["districts_without_a_map"] == ["0101"]
    made = len(calls)
    again = acs_tables.AcsTablesConnector(year=2019, tables=["B19013", "B28002"], retain_dir=tmp_path, client=_client(calls))
    run_connector(again)
    assert (again.result["inserted"], len(calls)) == (0, made)
    with connect() as conn:
        rows = conn.execute(
            "SELECT g.geography_type, f.estimate, f.margin_of_error FROM fact.acs_table_row_field f "
            "JOIN core.geography g USING (geography_id) WHERE f.release_year = 2019 AND f.estimate_field_id = 'B19013_E001'"
        ).fetchall()
    found = {r["geography_type"]: (r["estimate"], r["margin_of_error"]) for r in rows}
    assert found["nation"] == (62843.0, 121.0)
    assert found["county"] == (None, None)
    assert found["congressional_district"] == (49773.0, 762.0)


@pytest.mark.db
@pytest.mark.usefixtures("database")
def test_disagreement_with_the_field_catalog_loads_nothing(tmp_path: Path) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO catalog.dataset_field (dataset_id, field_id, valid_from, metadata) "
            "VALUES ('census.acs_5_bulk', 'B19013_E009', '2018-01-01', '{\"table_id\": \"B19013\"}')")
        conn.commit()
    with pytest.raises(acs_tables.AcsTableError, match="field catalog"):
        run_connector(acs_tables.AcsTablesConnector(year=2018, tables=["B19013"], retain_dir=tmp_path, client=_client()))
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM fact.acs_table_row WHERE release_year = 2018").fetchone()["n"] == 0
