"""Unit tests for the Senate eFD client helpers, HTML PTR parser, and Connector."""

from __future__ import annotations

import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

import pytest

from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.ingestion.senate_trades import SenateTradesConnector
from opendiscourse_research.ingestion.senate_trades_html import (
    normalize_transaction_type,
    parse_amount_range,
    parse_ptr_html,
)
from opendiscourse_research.providers.senate_efd import parse_report_link

SAMPLE_PTR_HTML = """
<html><body>
<h2>The Honorable John Boozman (Boozman, John)</h2>
<table>
  <thead>
    <tr>
      <th>#</th><th>Transaction Date</th><th>Owner</th><th>Ticker</th>
      <th>Asset Name</th><th>Asset Type</th><th>Type</th><th>Amount</th><th>Comment</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>1</td><td>11/27/2026</td><td>Joint</td><td>WFC</td>
      <td>Wells Fargo &amp; Company Common Stock</td><td>Stock</td><td>Sale (Full)</td>
      <td>$1,001 - $15,000</td><td>--</td>
    </tr>
    <tr>
      <td>2</td><td>11/28/2026</td><td>Spouse</td><td>--</td>
      <td>Example Muni Bond</td><td>Corporate Bond</td><td>Sale (Partial)</td>
      <td>$50,000,001 -</td><td>Sold partial lot</td>
    </tr>
  </tbody>
</table>
</body></html>
"""


def test_parse_report_link_electronic_and_paper() -> None:
    kind, rid, href, title = parse_report_link(
        '<a href="/search/view/ptr/9285785F-5C74-4160-B9CB-6A3D8D364F9F/" target="_blank">'
        "Periodic Transaction Report for 12/22/2026</a>"
    )
    assert kind == "electronic"
    assert rid == "9285785f-5c74-4160-b9cb-6a3d8d364f9f"
    assert href.startswith("/search/view/ptr/")
    assert "12/22/2026" in title

    pkind, prid, _, _ = parse_report_link(
        '<a href="/search/view/paper/11111111-2222-3333-4444-555555555555/">Paper PTR</a>'
    )
    assert pkind == "paper"
    assert prid == "11111111-2222-3333-4444-555555555555"


def test_parse_amount_range_and_transaction_type() -> None:
    assert parse_amount_range("$1,001 - $15,000") == (Decimal(1001), Decimal(15000))
    assert parse_amount_range("$50,000,001 -") == (Decimal(50000001), None)
    assert parse_amount_range("Over $50,000,000") == (Decimal(50000000), None)
    assert parse_amount_range("--") == (None, None)
    assert normalize_transaction_type("Purchase") == ("purchase", False)
    assert normalize_transaction_type("Sale (Partial)") == ("sale", True)
    assert normalize_transaction_type("Sale (Full)") == ("sale", False)
    assert normalize_transaction_type("Exchange") == ("exchange", False)


def test_parse_ptr_html_keeps_all_columns_and_comments() -> None:
    report = parse_ptr_html(SAMPLE_PTR_HTML)
    assert report.read_status == "read"
    assert report.expected == 2
    assert report.heading_name == "The Honorable John Boozman (Boozman, John)"

    t1, t2 = report.trades
    assert t1["published_row_number"] == "1"
    assert t1["traded_on"] == datetime.date(2026, 11, 27)
    assert t1["ticker"] == "WFC"
    assert t1["transaction_type"] == "sale"
    assert t1["is_partial_sale"] is False
    assert t1["amount_low"] == Decimal(1001)
    assert t1["amount_high"] == Decimal(15000)
    assert t1["comment"] is None
    assert t1["raw_record"]["Asset Name"] == "Wells Fargo & Company Common Stock"

    assert t2["ticker"] is None
    assert t2["ticker_text"] == "--"
    assert t2["is_partial_sale"] is True
    assert t2["amount_high"] is None
    assert t2["comment"] == "Sold partial lot"


def test_parse_ptr_html_distinguishes_no_table_and_empty() -> None:
    bounced = "<html><body><form><input name='prohibition_agreement' value='1'></form></body></html>"
    assert parse_ptr_html(bounced).read_status == "no_table"

    empty = "<table><thead><tr><th>#</th><th>Ticker</th></tr></thead><tbody></tbody></table>"
    assert parse_ptr_html(empty).read_status == "empty"


class _FakeEfdClient:
    def __init__(self, items: list[dict[str, Any]], html_by_url: dict[str, bytes]) -> None:
        self._items = items
        self._html_by_url = html_by_url

    def iter_ptrs(self, **_kw: Any) -> Any:
        yield from self._items

    def fetch_ptr_html(self, url: str) -> bytes | None:
        return self._html_by_url.get(url)


class _FakeConn:
    rowcount = 0

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def cursor(self) -> Self:
        return self

    def execute(self, *args: object) -> None:
        return None

    def commit(self) -> None:
        return None


def test_senate_connector_retains_html_resumes_and_never_name_matches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    items = [
        {
            "report_id": "done-id",
            "report_kind": "electronic",
            "report_url": "https://efdsearch.senate.gov/search/view/ptr/done-id/",
            "report_title": "PTR done",
            "first_name": "Jane",
            "last_name": "Done",
            "office": "Done, Jane (Senator)",
            "filed_on_text": "12/01/2026",
            "is_amendment": False,
        },
        {
            "report_id": "new-id",
            "report_kind": "electronic",
            "report_url": "https://efdsearch.senate.gov/search/view/ptr/new-id/",
            "report_title": "Periodic Transaction Report for 12/22/2026 (Amendment 1)",
            "first_name": "John",
            "last_name": "Boozman",
            "office": "Boozman, John (Senator)",
            "filed_on_text": "12/22/2026",
            "is_amendment": True,
        },
        {
            "report_id": "paper-id",
            "report_kind": "paper",
            "report_url": "https://efdsearch.senate.gov/search/view/paper/paper-id/",
            "report_title": "Paper PTR",
            "first_name": "Old",
            "last_name": "Senator",
            "office": "Senator, Old (Senator)",
            "filed_on_text": "01/15/2013",
            "is_amendment": False,
        },
    ]
    captured: dict[str, Any] = {}
    artifact_id = uuid4()

    import opendiscourse_research.ingestion.senate_trades as mod

    monkeypatch.setattr(mod, "current_artifacts", lambda _src: {})
    monkeypatch.setattr(
        mod,
        "storage_preview",
        lambda *_a, **_kw: {"approved": True, "reason": "ok", "path": str(tmp_path)},
    )
    monkeypatch.setattr(mod, "register_artifact", lambda *_a, **_kw: {"artifact_id": artifact_id})
    monkeypatch.setattr(mod, "connect", lambda: _FakeConn())
    monkeypatch.setattr(mod.repo, "completed_report_ids", lambda _conn, _year: {"done-id"})

    def _fake_save(_conn: Any, reports: list[dict[str, Any]], *, run_id: Any) -> dict[str, int]:
        captured["reports"] = list(reports)
        return {"reports": len(reports), "trades": sum(len(r["trades"]) for r in reports)}

    monkeypatch.setattr(mod.repo, "save_reports", _fake_save)

    class _FakeRun:
        run_id = uuid4()
        record_count = 0

        def record_target(self, *_a: Any, **_kw: Any) -> None:
            return None

    connector = SenateTradesConnector(
        year=2026,
        client=_FakeEfdClient(  # type: ignore[arg-type]
            items,
            {"https://efdsearch.senate.gov/search/view/ptr/new-id/": SAMPLE_PTR_HTML.encode("utf-8")},
        ),
        retain_dir=tmp_path / "raw",
    )
    monkeypatch.setattr(connector, "start_run", lambda: _FakeRun())
    monkeypatch.setattr(connector, "checkpoint", lambda ctx: ctx)

    run_connector(connector)

    assert connector.result["listed"] == 3
    assert connector.result["skipped_done"] == 1
    assert connector.result["reports"] == 2
    assert connector.result["trades"] == 2
    assert all(r["person_id"] is None and r["link_status"] == "no_official_id" for r in captured["reports"])
    assert captured["reports"][0]["is_amendment"] is True
    assert captured["reports"][1]["read_status"] == "paper"
    assert list((tmp_path / "raw").glob("*.html"))
