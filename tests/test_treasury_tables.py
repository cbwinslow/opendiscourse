"""The Treasury's tables: stored as published, replaced only when they change, and stopped by anything the saved catalogue does not explain."""

from __future__ import annotations

import gzip
import json
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import treasury_tables as tt
from opendiscourse_research.ingestion.connector import run_connector

SHORT, LONG = "debt_to_penny", "rcm"


def _value(column: tt.Column, day: str, number: int) -> str:
    if column.name in tt.CALENDAR:
        return str(tt.CALENDAR[column.name](date.fromisoformat(day))).zfill(2)
    return {"DATE": day, "STRING": f"text {number}: a'b", "INTEGER": str(number)}.get(column.published_type, f"-{number}.50")


def _row(table: tt.PublishedTable, day: str, number: int) -> dict[str, str]:
    return {c.name: _value(c, day, number) for c in table.columns}


class Treasury:
    """Answers like the service: its catalogue, and pages of rows filtered by year."""

    def __init__(self) -> None:
        self.saved = tt.tables()
        self.rows = {name: [_row(self.saved[name], f"{year}-0{n}-15", n) for year in (2024, 2025, 2026) for n in (1, 2, 3)] for name in (SHORT, LONG)}
        self.updated, self.asked, self.fail, self.repeat = "2026-01-01", 0, 0, False
        self.unserved = 0  # rows the service counts but never sends
        self.extra: dict[str, Any] = {}

    def catalogue(self) -> list[dict[str, Any]]:
        return [{"title": t.dataset, "apis": [{
            "endpoint_txt": t.path[1:], "table_name": t.title, "table_description": t.description, "row_definition": t.row_means, "update_frequency": t.frequency,
            "earliest_date": "2024-01-15", "latest_date": "2026-03-15", "last_updated": self.updated, "row_count": 9,
            "fields": [{"column_name": c.name, "pretty_name": c.title, "data_type": c.published_type, "definition": c.meaning, "sort_order_nbr": n} for n, c in enumerate(t.columns)]
            + ([{"column_name": "new_one", "pretty_name": "New", "data_type": "STRING", "definition": "", "sort_order_nbr": 99}] if self.extra.get("column") == t.name else []),
        }]} for t in self.saved.values()]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/metadata/"):
            return httpx.Response(200, json=self.catalogue())
        if self.fail:
            self.fail -= 1
            return httpx.Response(503)
        table = next(t for t in self.saved.values() if t.path == request.url.path)
        rows = self.rows[table.name]
        asked = request.url.params
        if "filter" in asked:
            low, high = (part.rsplit(":", 1)[1] for part in asked["filter"].split(","))
            rows = [r for r in rows if low <= r[str(table.by_year)] <= high]
        size, page = int(asked["page[size]"]), int(asked.get("page[number]", 1))
        self.asked += size > 1
        stated = len(rows) + self.unserved
        pages = -(-stated // size)
        if page > max(pages, 1):
            return httpx.Response(404)
        found = rows[(page - 1) * size:page * size]
        found = rows[:len(found)] if self.repeat else found
        return httpx.Response(200, json={"data": found, "meta": {"total-count": stated, "total-pages": pages}})


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Treasury:
    monkeypatch.setattr(tt, "data_root", lambda: tmp_path)
    monkeypatch.setattr(tt, "PAGE", 2)
    return Treasury()


def _load(service: Treasury, *names: str, everything: bool = False) -> dict[str, Any]:
    connector = tt.TreasuryTablesConnector(only=names or (SHORT, LONG), everything=everything, http=httpx.Client(transport=httpx.MockTransport(service)), sleep=lambda _: None)
    run_connector(connector)
    return connector.result


def _held(table: str) -> list[dict[str, Any]]:
    with connect() as conn:
        return [dict(r) for r in conn.execute(f"SELECT * FROM treasury.{table} ORDER BY record_date")]


def test_the_saved_catalogue_is_usable() -> None:
    saved = tt.tables()
    assert len(saved) == 186 and max(map(len, saved)) <= 50
    assert not {"published_table", "published_column", "table_file"} & saved.keys()
    assert all(t.stored for t in saved.values())
    for (table, column), kind in tt.STORED_AS.items():
        assert {c.name: c.stored_type for c in saved[table].columns}[column] == kind, "every special rule must name a real column"
    assert set(tt.SHORT_NAMES.values()) <= saved.keys()
    with pytest.raises(ValueError, match="new type"):
        tt.stored_type("x", "y", "BLOB", dated=True)


@pytest.mark.db
def test_tables_are_loaded_refreshed_and_left_alone(database: None, service: Treasury) -> None:
    first = _load(service)
    assert first["finished"] and first["rows_written"] == 18
    rows = _held(SHORT)
    assert rows[0]["record_date"] == date(2024, 1, 15) and "record_fiscal_year" not in rows[0]
    assert Decimal("-1.50") in rows[0].values()
    with connect() as conn:
        assert [r["year"] for r in conn.execute("SELECT year FROM treasury.table_file WHERE table_name = %s ORDER BY 1", (LONG,))] == [2024, 2025, 2026]
        assert conn.execute("SELECT count(*) AS n FROM treasury.published_table").fetchone()["n"] == 186  # type: ignore[index]
        assert conn.execute("SELECT stored_type FROM treasury.published_column WHERE table_name = %s AND column_name = 'record_fiscal_year'", (SHORT,)).fetchone()["stored_type"] is None  # type: ignore[index]

    asked = service.asked
    assert _load(service)["rows_written"] == 0 and service.asked == asked, "nothing was updated, so nothing is fetched"

    service.updated = "2099-01-01"
    assert _load(service)["rows_written"] == 0 and service.asked > asked, "fetched again, but the files are the same"

    added = service.rows[LONG]
    added.append(_row(service.saved[LONG], "2024-07-15", 7))  # an older year is revised
    service.rows[SHORT][0] = _row(service.saved[SHORT], "2024-01-15", 9)
    again = _load(service)
    assert again["finished"] and again["rows_written"] == 9 + 4
    assert len(_held(LONG)) == 10 and Decimal("-9.50") in _held(SHORT)[0].values()


@pytest.mark.db
@pytest.mark.parametrize(("spoil", "reason"), [
    (lambda s: s.rows[SHORT][0].update(record_fiscal_year="1999"), "record_fiscal_year is '1999' but record_date is 2024-01-15"),
    (lambda s: s.rows[SHORT][0].update(tot_pub_debt_out_amt="'-5"), "a form not seen before"),
    (lambda s: s.rows[SHORT][0].update(tot_pub_debt_out_amt="*"), "not what the catalogue says"),
    (lambda s: s.rows[SHORT][1].update(surprise="x"), "other columns than the first"),
    (lambda s: s.extra.update(column=SHORT), "its columns changed: new_one"),
    (lambda s: setattr(s, "repeat", True), "arrived twice"),
])
def test_a_surprise_stops_its_table_and_no_other(database: None, service: Treasury, spoil: Any, reason: str) -> None:
    _load(service, everything=True)
    before = _held(SHORT)
    spoil(service)
    service.updated = "2099-01-01"
    found = _load(service, SHORT, everything=True)
    assert not found["finished"] and reason in found["problems"][SHORT]
    assert _held(SHORT) == before
    with connect() as conn:
        assert conn.execute("SELECT status FROM ingest.run WHERE dataset_id = %s ORDER BY started_at DESC LIMIT 1", (tt.SOURCE_ID,)).fetchone()["status"] == "partial"  # type: ignore[index]


@pytest.mark.db
def test_a_row_outside_the_stated_years_is_noticed(database: None, service: Treasury) -> None:
    service.rows[LONG].append(_row(service.saved[LONG], "2020-01-15", 5))
    assert "differ from the whole table by 1 rows" in _load(service, LONG, everything=True)["problems"][LONG]


@pytest.mark.db
def test_fewer_rows_than_stated_are_loaded_and_reported(database: None, service: Treasury) -> None:
    check = next(c for c in yaml.safe_load((Path(__file__).parents[1] / "inventory" / "checks.yaml").read_text())["checks"] if c["id"] == "treasury-complete")
    service.unserved = 1  # nine rows in pages of two: the fifth page is the last, and ends early
    found = _load(service, SHORT, everything=True)
    assert found["finished"] and len(_held(SHORT)) == 9
    with connect() as conn:
        assert conn.execute("SELECT row_count, stated_count FROM treasury.table_file WHERE table_name = %s", (SHORT,)).fetchone() == {"row_count": 9, "stated_count": 10}
        assert {"item": SHORT, "detail": "the Treasury states 10 rows and served 9"} in conn.execute(check["sql"]).fetchall()
    service.unserved = 0
    _load(service, SHORT, everything=True)
    with connect() as conn:
        assert not [r for r in conn.execute(check["sql"]) if "states" in r["detail"]]


@pytest.mark.db
def test_a_short_outage_is_waited_out_and_a_long_one_reported(database: None, service: Treasury) -> None:
    service.fail = 3
    assert _load(service, SHORT, everything=True)["finished"]
    service.fail = 99
    assert "did not answer" in _load(service, SHORT, everything=True)["problems"][SHORT]


def test_the_same_data_makes_the_same_file(service: Treasury) -> None:
    connector = tt.TreasuryTablesConnector(only=[SHORT], http=httpx.Client(transport=httpx.MockTransport(service)))
    content, rows, stated = connector.fetch(service.saved[SHORT], 0)
    assert (content, rows, stated) == connector.fetch(service.saved[SHORT], 0) and rows == stated == 9
    assert json.loads(gzip.decompress(content).splitlines()[0])["rows"] == 9


def test_an_asterisk_is_no_amount_but_is_kept() -> None:
    table = tt.tables()["mspd_table_2"]
    row = _row(table, "2024-01-31", 1) | {"total_mil_amt": " * ", "debt_held_public_mil_amt": "(*)"}
    lines = [json.dumps({"columns": list(row)}), json.dumps(list(row.values()))]
    found = dict(zip(table.names, next(tt.read_piece(table, gzip.compress("\n".join(lines).encode()))), strict=True))
    assert found["total_mil_amt"] is None and set(found["marks"].split("; ")) == {"total_mil_amt *", "debt_held_public_mil_amt (*)"}
    assert tt.MARKED <= tt.tables().keys() and all("marks" not in {c.name for c in t.columns} for t in tt.tables().values())


def test_an_unknown_table_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown Treasury table: nope"):
        tt.TreasuryTablesConnector(only=["nope"])
