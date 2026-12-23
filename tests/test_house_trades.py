"""House trade reports: reading every printed field, checking the count, and linking only when safe."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from db_cluster import cloned_database

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import house_trades as ht
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.house_trades_text import amount_range, parse_text
from opendiscourse_research.providers.house_fd import HouseFdClient

REPORT = """
                         Filing ID #20026727
Name:                 Hon. Jane Smith
Status:               Member
State/District: CA12
ID   Owner Asset                 Transaction Date Notification Amount
         JT   Wright Medical Group N.V. - ordinary S (partial) 02/01/2025 03/01/2025 $15,001 -
              Shares (WMGI) [ST]                                         $50,000 gfedcb
              F\0\0\0\0\0 S\0\0\0\0\0: New
              S\0\0\0 O\0: Smith Family Trust
              D\0\0\0: Sold to pay for a house on the other side of
              the river
         SP   Big Fund P 02/03/0202 03/01/2025 Over $50,000,000
              Filing Status: Amended
              Location: Reno, NV, US
              Comments: late
* For the complete list of asset type abbreviations, please visit the site.
I         P       O
     Yes        No
Digitally Signed: Hon. Jane Smith , 03/04/2025
"""


def test_every_printed_field_is_read() -> None:
    report = parse_text(REPORT)
    assert (report.read_status, report.filer_status, report.seat, report.signed_on) == ("read", "Member", "CA12", dt.date(2025, 3, 4))
    first, second = report.trades
    assert first == {
        "transaction_id": None, "owner_code": "JT", "asset": "Wright Medical Group N.V. - ordinary Shares (WMGI) [ST]", "ticker": "WMGI",
        "asset_type_code": "ST", "transaction_type": "sale", "is_partial_sale": True, "traded_on": dt.date(2025, 2, 1), "notified_on": dt.date(2025, 3, 1),
        "amount_text": "$15,001 - $50,000", "amount_low": Decimal(15001), "amount_high": Decimal(50000), "gain_over_200": None,
        "filing_status": "New", "held_in": "Smith Family Trust", "description": "Sold to pay for a house on the other side of the river",
        "location": None, "comments": None,
    }
    assert (second["traded_on"], second["amount_low"], second["amount_high"]) == (None, Decimal(50000000), None), "an impossible year is not guessed"
    assert (second["filing_status"], second["location"], second["comments"]) == ("Amended", "Reno, NV, US", "late")


def test_the_2014_forms_with_small_letter_codes_are_read_the_same() -> None:
    old = REPORT.replace(" S (partial) ", " s (partial) ").replace(" JT ", " jT ").replace(" SP ", " sP ")
    assert parse_text(old).trades == parse_text(REPORT).trades


def test_the_open_ended_band_for_a_spouse_is_read_with_its_wrapped_amount() -> None:
    form = [
        "Name: Hon. Example Person  Status: Member  State/District: CA52 and more words to make a readable form with enough text in it",
        "ID   Owner Asset                 Transaction Date Notification Amount",
        "         SP   U.S. Treasury Bills    S        02/18/2016 02/29/2016 Spouse/DC over",
        "                                                              $1,000,000",
        "              Filing Status: New",
    ]
    report = parse_text("\n".join(form))
    trade = report.trades[0]
    assert (report.read_status, trade["asset"]) == ("read", "U.S. Treasury Bills")
    assert (trade["amount_text"], trade["amount_low"], trade["amount_high"]) == ("Spouse/DC Over $1,000,000", Decimal(1000000), None)
    assert parse_text("\n".join([*form[:3], form[4]])).read_status == "count_mismatch", "an amount without its number is noticed"


def test_a_lone_over_and_an_amount_under_a_dollar_are_read() -> None:
    form = [
        "Name: Hon. Example Person  Status: Member  State/District: CA52 and more words to make a readable form with enough text in it",
        "         JT   Property Trust Inc s 01/09/2020 01/10/2020 over gfedc",
        "                                                              $50,000,000",
        "              Filing Status: New",
        "         SP   Charles Schwab S  02/22/2019 09/12/2020 $.25   gfedc",
        "              Filing Status: New",
    ]
    report = parse_text("\n".join(form))
    assert report.read_status == "read"
    assert [(t["amount_text"], t["amount_low"], t["amount_high"]) for t in report.trades] == [
        ("Over $50,000,000", Decimal(50000000), None), ("$.25", Decimal("0.25"), Decimal("0.25"))]


def test_a_lost_row_or_a_cut_amount_is_noticed_and_a_picture_is_not_guessed_at() -> None:
    assert parse_text(REPORT.replace("Big Fund P ", "Big Fund ? ")).read_status == "count_mismatch"
    assert parse_text(REPORT.replace("$50,000 gfedcb", "")).read_status == "count_mismatch"
    assert parse_text("\0 \n").read_status == "scanned"
    assert amount_range("$1,234.50") == (Decimal("1234.50"), Decimal("1234.50"))


def _report(**changes: Any) -> dict[str, Any]:
    smith = {"person_id": "p1", "family_name": "Smith", "full_name": "Jane Smith"}
    return {"document_id": "d", "filer_status": "Member", "seat": "CA12", "listed_seat": "CA12", "filed_last": "Smith", "holders": [smith], **changes}


@pytest.mark.parametrize(("changes", "status"), [
    ({}, "linked"),
    ({"filed_last": "Smith-Jones Jr."}, "linked"),
    ({"filer_status": "Officer or Employee"}, "not_a_member_filing"),
    ({"filer_status": None}, "not_a_member_filing"),
    ({"seat": "CA11"}, "seat_differs"),
    ({"holders": []}, "no_sitting_member"),
    ({"holders": [{"person_id": "p1"}, {"person_id": "p2"}]}, "several_members"),
    ({"filed_last": "Pelosi"}, "name_conflict"),
])
def test_a_link_needs_the_member_status_the_seat_and_one_holder(changes: dict[str, Any], status: str) -> None:
    person, got, _ = ht.decide_link(_report(**changes))
    assert got == status and (person == "p1") == (status == "linked")


def test_the_download_retries_reports_missing_files_and_refuses_web_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("opendiscourse_research.providers.house_fd.time.sleep", lambda seconds: None)
    answers = iter([httpx.Response(503), httpx.Response(200, content=b"%PDF-1"), httpx.Response(404), *[httpx.Response(200, text="<html>")] * 4])
    client = HouseFdClient(client=httpx.Client(transport=httpx.MockTransport(lambda request: next(answers))))
    assert client.trade_report(2025, "1") == b"%PDF-1"
    assert client.trade_report(2025, "2") is None
    with pytest.raises(RuntimeError, match="not a PDF"):
        client.trade_report(2025, "3")


class _Client:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def trade_report(self, year: int, doc_id: str) -> bytes | None:
        self.asked.append(doc_id)
        return None if doc_id == "3" else f"%PDF {doc_id}".encode()


@pytest.fixture(scope="module")
def trades_db() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        with connect() as conn:
            artifact = conn.execute("INSERT INTO ingest.artifact (dataset_id, remote_url, local_path, artifact_key, status) VALUES "
                                    "('congress.legislators', 'https://example.test/terms', 'terms', 'test-terms', 'planned') RETURNING artifact_id").fetchone()["artifact_id"]
            house = conn.execute("INSERT INTO core.organization (name, organization_type) VALUES ('Test House', 'chamber') RETURNING organization_id").fetchone()["organization_id"]
            for bioguide, name, start, end in (("S000001", "Smith", "2023-01-03", "2025-01-03"), ("J000001", "Jones", "2025-01-03", "2027-01-03")):
                person = conn.execute("INSERT INTO core.person (full_name, family_name) VALUES (%s, %s) RETURNING person_id", (f"Test {name}", name)).fetchone()["person_id"]
                conn.execute("INSERT INTO core.person_identifier (person_id, namespace, external_id) VALUES (%s, 'bioguide', %s)", (person, bioguide))
                conn.execute("INSERT INTO core.membership (person_id, organization_id, role, start_date, end_date, source_artifact_id, metadata) VALUES (%s, %s, 'representative', %s, %s, %s, "
                             "'{\"state\": \"CA\", \"district\": 12}')", (person, house, start, end, artifact))
            for doc, last, filed in (("1", "Jones", "2025-06-01"), ("2", "Smith", "2025-01-20"), ("3", "Jones", "2025-06-02")):
                conn.execute("INSERT INTO core.document (document_type, source_key, title, published_at, canonical_url, artifact_id, metadata) VALUES "
                             "('house_financial_disclosure', %s, 't', %s, 'https://example.test/x.pdf', %s, jsonb_build_object('doc_id', %s::text, 'year', 2025, "
                             "'filing_type', 'P', 'state_dst', 'CA12', 'last', %s::text))", (f"2025:{doc}", f"{filed}T00:00Z", artifact, doc, last))
            conn.commit()
        yield


@pytest.mark.db
def test_a_year_loads_links_the_sitting_member_only_and_resumes(trades_db: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ht, "read_pdf", lambda body: parse_text(REPORT))
    client = _Client()
    connector = ht.HouseTradesConnector(year=2025, client=client, retain_dir=tmp_path, workers=1)
    run_connector(connector)
    assert (connector.result["reports"], connector.result["trades"]) == (3, 4)
    assert connector.result["read_status"] == {"read": 2, "not_published": 1}
    with connect() as conn:
        rows = conn.execute("SELECT r.doc_id, r.link_status, p.family_name FROM fact.house_trade_report r LEFT JOIN core.person p USING (person_id) ORDER BY 1").fetchall()
    assert [tuple(row.values()) for row in rows] == [("1", "linked", "Jones"), ("2", "several_members", None), ("3", "not_a_member_filing", None)]
    again = ht.HouseTradesConnector(year=2025, client=client, retain_dir=tmp_path, workers=1)
    run_connector(again)
    assert client.asked == ["1", "2", "3", "3"], "kept files are not fetched twice"
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM fact.house_trade").fetchone()["n"] == 4


@pytest.mark.db
def test_a_year_without_its_index_says_what_to_run(trades_db: None, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="load-house-fd --year 2019"):
        run_connector(ht.HouseTradesConnector(year=2019, client=_Client(), retain_dir=tmp_path))
