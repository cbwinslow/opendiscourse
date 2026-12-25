"""Individual contributions: every value kept as printed, whole cycles only, resumable, replaced when the FEC publishes anew."""

from __future__ import annotations

import datetime as dt
import os
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import httpx
import pytest
from db_cluster import cloned_database

pytest.importorskip("duckdb", reason="needs the ingest extra")

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.config import settings
from opendiscourse_research.db import connect
from opendiscourse_research.files import DamagedFileError
from opendiscourse_research.ingestion import bulk
from opendiscourse_research.ingestion import fec_individuals as fi
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.providers.fec import FecBulkClient
from opendiscourse_research.repositories import compression


def line(sub: int, *, cmte: str = "C00000001", name: str = "DOE, JANE", date: str = "03151980", amount: str = "500", memo: str = "", employer: str = "ACME") -> str:
    return f"{cmte}|N|Q1|P|80031234567|15|IND|{name}|SAN JUAN|PR|00901|{employer}|TEACHER|{date}|{amount}||T{sub}|77|{memo}||{sub}"


LINES = [
    line(3, cmte="C00000002", name='O"BRIEN, "PAT" \\ JR', amount="-250.55"),
    line(1, name=" PADDED  ", memo="X"),
    line(2, date="2291991"),
    line(4, date="", employer=""),
    line(5, date="13451980", name="PEÑA, ANA"),
    line(6, cmte="C00000002", date="01010000"),
]


class Publisher:
    """The FEC's server, holding one archive that a test can replace."""

    def __init__(self) -> None:
        self.modified, self.body, self.downloads = "", b"", 0

    def publish(self, folder: Path, lines: list[str] | bytes, *, day: int = 1, parts: list[bytes] | None = None) -> None:
        text = lines if isinstance(lines, bytes) else ("\n".join(lines) + "\n").encode()
        with ZipFile(folder / "out.zip", "w") as out:
            out.writestr("itcont.txt", text)
            for number, part in enumerate(parts or []):
                out.writestr(f"by_date/itcont_1980_{number}.txt", part)
        self.body, self.modified = (folder / "out.zip").read_bytes(), f"Tue, {day:02d} Dec 2026 07:00:00 GMT"

    def answer(self, request: httpx.Request) -> httpx.Response:
        headers = {"last-modified": self.modified, "content-type": "application/zip"}
        if request.method == "HEAD":
            return httpx.Response(200, headers={**headers, "content-length": str(len(self.body))})
        self.downloads += 1
        return httpx.Response(200, headers=headers, content=self.body)


@pytest.fixture(params=["off", "auto"])
def fec(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Publisher]:
    monkeypatch.setattr(settings, "table_compression", request.param)
    monkeypatch.setattr(settings, "data_root", str(tmp_path / "raw"))
    monkeypatch.setattr(settings, "free_space_floor_gb", 0)
    monkeypatch.setattr(fi, "BLOCK_LINES", 2)
    server = Publisher()
    monkeypatch.setattr(bulk, "client", lambda: httpx.Client(transport=httpx.MockTransport(server.answer)))
    with cloned_database():
        sync_inventory()
        if request.param == "auto":
            with connect() as conn:
                if not compression.available(conn):
                    assert not os.environ.get("OPENDISCOURSE_REQUIRE_TIMESCALEDB")
                    pytest.skip("this server has no TimescaleDB")
        yield server


def load(server: Publisher, **options: Any) -> dict[str, Any]:
    client = FecBulkClient(client=httpx.Client(transport=httpx.MockTransport(server.answer)))
    connector = fi.IndividualContributionsConnector(1980, client=client, **options)
    run_connector(connector)
    return connector.result


def rows(query: str) -> list[tuple[Any, ...]]:
    with connect() as conn:
        return [tuple(row.values()) for row in conn.execute(query).fetchall()]


VIEW = "fact.fec_individual_contribution"


@pytest.mark.db
def test_every_value_is_kept_as_printed(fec: Publisher, tmp_path: Path) -> None:
    fec.publish(tmp_path, LINES, parts=[("\n".join(LINES[:2]) + "\n").encode(), ("\n".join(LINES[2:]) + "\n").encode()])
    result = load(fec)
    assert (result["rows_loaded"], result["rows_held"], result["complete"], result["amount_total"]) == (6, 6, True, "2249.45")
    assert rows(f"SELECT sub_id, source_line, name, transaction_date, transaction_date_text, transaction_amt, memo_cd, employer, zip_code FROM {VIEW} ORDER BY 1") == [
        (1, 2, " PADDED  ", dt.date(1980, 3, 15), None, Decimal("500.00"), "X", "ACME", "00901"),
        (2, 3, "DOE, JANE", None, "2291991", Decimal("500.00"), None, "ACME", "00901"),
        (3, 1, 'O"BRIEN, "PAT" \\ JR', dt.date(1980, 3, 15), None, Decimal("-250.55"), None, "ACME", "00901"),
        (4, 4, "DOE, JANE", None, None, Decimal("500.00"), None, None, "00901"),
        (5, 5, "PEÑA, ANA", None, "13451980", Decimal("500.00"), None, "ACME", "00901"),
        (6, 6, "DOE, JANE", None, "01010000", Decimal("500.00"), None, "ACME", "00901"),
    ]
    if result["compressed"]:
        assert rows("SELECT count(*) FROM timescaledb_information.chunks WHERE hypertable_name = 'fec_individual_item' AND is_compressed") == [(3,)]


@pytest.mark.db
def test_a_line_in_the_old_encoding_is_read(fec: Publisher, tmp_path: Path) -> None:
    fec.publish(tmp_path, line(1, employer="O\xbfCONNELL").encode("latin-1") + b"\n" + line(2, employer="O\xbfCONNELL").encode() + b"\n")
    load(fec)
    assert rows(f"SELECT DISTINCT employer FROM {VIEW}") == [("O¿CONNELL",)]


@pytest.mark.db
def test_an_interrupted_load_stays_hidden_and_continues(fec: Publisher, tmp_path: Path) -> None:
    fec.publish(tmp_path, LINES)
    first = load(fec, blocks=1)
    assert (first["rows_loaded"], first["rows_held"], first["complete"]) == (2, 2, False)
    assert rows(f"SELECT count(*) FROM {VIEW}") == [(0,)]
    second = load(fec)
    assert (second["rows_loaded"], second["rows_held"], second["complete"]) == (4, 6, True)
    third = load(fec)
    assert (third["rows_loaded"], third["complete"], fec.downloads) == (0, True, 1)


@pytest.mark.db
def test_a_new_publication_replaces_the_cycle_at_once(fec: Publisher, tmp_path: Path) -> None:
    fec.publish(tmp_path, LINES)
    load(fec)
    fec.publish(tmp_path, [line(9), line(1), line(8)], day=8)
    load(fec, blocks=1)
    assert rows(f"SELECT count(*) FROM {VIEW}") == [(6,)]  # the old cycle until the new one is whole
    load(fec)
    assert rows(f"SELECT array_agg(sub_id ORDER BY sub_id) FROM {VIEW}") == [([1, 8, 9],)]
    assert rows("SELECT count(*), count(DISTINCT load_key / 1000) AS files FROM fact.fec_individual_item") == [(3, 1)]
    assert rows("SELECT count(*) FROM fact.fec_individual_file") == [(1,)]
    kept = rows("SELECT local_path FROM ingest.artifact WHERE artifact_key = 'fec-indiv-1980'")  # gitleaks:allow - the name of a kept file, not a key
    assert len(kept) == 2 and all(Path(path).is_file() for path, in kept)
    assert load(fec, reload=True)["rows_loaded"] == 3
    assert rows("SELECT count(*) FROM fact.fec_individual_item") == [(3,)]


@pytest.mark.db
@pytest.mark.parametrize(
    ("bad", "message"),
    [
        ([line(1), line(2) + "|extra"], "lines from 1"),
        ([line(1), "C1|N"], "lines from 1"),
        ([line(1), line(2, amount="12x")], "lines from 1"),
    ],
    ids=["too many values", "too few values", "not an amount"],
)
def test_a_broken_line_stops_the_load(fec: Publisher, tmp_path: Path, bad: list[str], message: str) -> None:
    fec.publish(tmp_path, bad)
    with pytest.raises(DamagedFileError, match=message):
        load(fec)
    assert rows("SELECT count(*) FROM fact.fec_individual_item") == [(0,)]


@pytest.mark.db
def test_a_repeated_record_keeps_the_cycle_hidden(fec: Publisher, tmp_path: Path) -> None:
    fec.publish(tmp_path, [line(1), line(2), line(1)])
    with pytest.raises(RuntimeError, match="3 rows loaded, 3 held, 2 different"):
        load(fec)
    assert rows(f"SELECT count(*) FROM {VIEW}") == [(0,)]


@pytest.mark.db
def test_a_changed_value_undoes_its_block(fec: Publisher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fec.publish(tmp_path, LINES)
    real = fi.compress_range

    def tamper(conn: Any, layout: Any, key: int) -> None:
        if key % 1000 == 2:
            conn.execute("UPDATE fact.fec_individual_item SET city = 'ELSEWHERE' WHERE load_key = %s AND sub_id = 4", (key,))
        real(conn, layout, key)

    monkeypatch.setattr(fi, "compress_range", tamper)
    with pytest.raises(RuntimeError, match="this block was undone"):
        load(fec)
    assert rows("SELECT count(*) FROM fact.fec_individual_item") == [(2,)]


def test_an_archive_with_other_files_is_refused(tmp_path: Path) -> None:
    server = Publisher()
    server.publish(tmp_path, LINES, parts=[b"something else\n"])
    with pytest.raises(DamagedFileError, match="do not add up"):
        fi.main_member(tmp_path / "out.zip")


@pytest.mark.parametrize("cycle", [1978, 2025])
def test_only_published_cycles(cycle: int) -> None:
    with pytest.raises(ValueError, match="even year from 1980"):
        fi.IndividualContributionsConnector(cycle)
