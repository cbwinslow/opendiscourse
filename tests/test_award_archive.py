"""Yearly federal award files: summing, codes, recipient links and safe reloads."""

from __future__ import annotations

import csv
import io
import zipfile
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from db_cluster import cloned_database

pytest.importorskip("duckdb", reason="needs the ingest extra")

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import award_archive as aa
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.providers import (
    usaspending_archive as provider,
)


def _zip(path: Path, family: str, parts: list[list[dict[str, str]]]) -> Path:
    names = aa.COLUMNS[family]
    with zipfile.ZipFile(path, "w") as out:
        for number, rows in enumerate(parts, start=1):
            text = io.StringIO()
            writer = csv.DictWriter(text, fieldnames=[*names.values(), "not_used"])
            writer.writeheader()
            for row in rows:
                writer.writerow({names[k]: v for k, v in row.items()} | {"not_used": "x"})
            out.writestr(f"part_{number}.csv", text.getvalue())
    return path


def _contract(txn: str, award: str, amount: str, day: str, **more: str) -> dict[str, str]:
    return {
        "txn": txn, "award_key": award, "amount": amount, "action_date": day, "type_code": "B", "recipient_uei": "AAAABBBBCCC1",
        "recipient_name": "ACME", "agency_code": "075", "sub_agency_code": "7523", "agency_name": "HHS", "sub_agency_name": "CDC",
        "place_state": "08", "place_county": "08069", "place_cd": "CO-02", **more,
    }


PARTS = [
    [_contract("t1", "CONT_AWD_1", "100.50", "2011-11-14", description='two\nlines, "quoted"'), _contract("t2", "CONT_AWD_2", "7", "2012-01-01")],
    [_contract("t3", "CONT_AWD_1", "-0.50", "2012-02-01", recipient_name="ACME INC", place_cd="CO-90"),
     _contract("t4", "CONT_IDV_3", "", "2012-02-01", type_code="", idv_code="B", recipient_uei="")],
]


def _read(work: Path) -> dict[str, list[str]]:
    with (work / "awards.csv").open(newline="") as source:
        return {row[0]: row for row in csv.reader(source)}


def test_transactions_sum_across_parts_and_the_latest_describes_the_award(tmp_path: Path) -> None:
    summary = aa.summarise(_zip(tmp_path / "a.zip", "contracts", PARTS), "contracts", tmp_path)
    assert (summary["transactions"], summary["awards"], summary["obligated"]) == (4, 3, Decimal("107.00"))
    rows = _read(tmp_path)
    first = rows["CONT_AWD_1"]
    assert (first[1], first[6], first[10], first[11], first[19], first[21]) == ("contracts", "ACME INC", "08069", "", "100.00", "2")
    assert (rows["CONT_AWD_2"][11], rows["CONT_IDV_3"][1]) == ("0802", "contract_vehicles")


def test_unpadded_county_codes_and_loans(tmp_path: Path) -> None:
    row = {"txn": "t", "award_key": "ASST_1", "amount": "0", "loan": "900", "action_date": "2008-09-30", "type_code": "07",
           "recipient_state": "22", "recipient_county": "2273.0", "recipient_cd": "LA-05"}
    untyped = {**row, "txn": "u", "award_key": "ASST_2", "type_code": "-1"}
    aa.summarise(_zip(tmp_path / "a.zip", "assistance", [[row, untyped]]), "assistance", tmp_path)
    saved = _read(tmp_path)["ASST_1"]
    assert _read(tmp_path)["ASST_2"][1] == "unspecified"
    assert (saved[1], saved[7], saved[8], saved[20]) == ("loans", "22073", "2205", "900.00")


def test_repeated_transactions_are_refused(tmp_path: Path) -> None:
    same = _contract("t1", "CONT_AWD_1", "1", "2012-01-01")
    with pytest.raises(ValueError, match="1 distinct transactions"):
        aa.summarise(_zip(tmp_path / "a.zip", "contracts", [[same, same]]), "contracts", tmp_path)


def test_a_short_download_is_tried_again_then_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(provider.time, "sleep", lambda seconds: None)
    bodies = iter([b"PK", b"PKfull"])
    http = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=next(bodies))))
    file = provider.ArchiveFile("f.zip", "https://example.gov/f.zip", "2026-12-16", 6)
    assert provider.download(file, tmp_path / "f", http=http) and (tmp_path / "f").read_bytes() == b"PKfull"
    short = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"PK")))
    with pytest.raises(RuntimeError, match="2 of 6 bytes"):
        provider.download(file, tmp_path / "g", http=short)


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
@pytest.mark.usefixtures("database")
def test_reload_is_skipped_and_a_newer_file_replaces_the_year(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def load(name: str, parts: list[list[dict[str, str]]]) -> dict[str, object]:
        source = _zip(tmp_path / f"src-{name}", "contracts", parts)
        file = provider.ArchiveFile(name, f"https://example.gov/{name}", "2026-12-16", source.stat().st_size)
        monkeypatch.setattr(provider, "find", lambda year, family: file)

        def fetch(found: provider.ArchiveFile, dest: Path) -> str:
            import hashlib
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(source.read_bytes())
            return hashlib.sha256(source.read_bytes()).hexdigest()

        monkeypatch.setattr(provider, "download", fetch)
        connector = aa.AwardArchiveConnector(fiscal_year=2012, family="contracts", retain_dir=tmp_path / "kept")
        run_connector(connector)
        return connector.result

    first = load("one.zip", PARTS)
    assert (first["awards"], first["new_recipients"], first["linked_to_a_recipient"]) == (3, 1, 2)
    assert load("one.zip", PARTS)["already_loaded"] is True
    second = load("two.zip", [PARTS[0]])
    assert (second["awards"], second["new_recipients"]) == (2, 0)
    with connect() as conn:
        rows = conn.execute(
            "SELECT o.name, sum(a.obligated_amount) AS total FROM fact.federal_award_year a "
            "JOIN core.organization o ON o.organization_id = a.recipient_organization_id GROUP BY 1").fetchall()
    assert [(r["name"], r["total"]) for r in rows] == [("ACME INC", Decimal("107.50"))]
    assert not list((tmp_path / "kept").glob(".work*"))
